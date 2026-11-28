"""Lanza una ola de pasos en paralelo (o en serie) y mide cuanto gasta.

  python ola.py plan.json [--modo paralelo|serie] [--proveedores claude,codex,antigravity] [--timeout 1800]

plan.json:
  {"pasos": [{"id": "login", "rol": "builder", "dificultad": "media", "archivos": ["src/login.py"],
              "encargo": "Agrega validacion al formulario de login.", "modelo": "codex:gpt-6.1-terra:medium"}]}
  "modelo" es opcional: si falta, decide el enrutador entre los --proveedores (los que elija el usuario).
  Opcional por paso: "verificar" (comando con que el bot comprueba su trabajo; a Claude solo se le habilita ese).
  Opcional en el plan: "compartir" (carpetas del repo, p. ej. node_modules, que se enlazan en cada copia).

Cada paso trabaja en su propia copia del repo (git worktree, rama ola/<ola>-<id>) con FOREMAN_ROL definido y la linea
ARCHIVOS en el encargo, asi la guarda de archivos sabe que puede tocar. En paralelo los pasos no pueden compartir
archivos. Al terminar NO integra nada: deja las ramas para que el jefe revise y haga merge.

Mide por paso: tokens (entrada, cache, salida, razonamiento), duracion y codigo de salida; por ola: tiempo de pared,
suma de duraciones y cuota gastada por proveedor (5 h y semana, lectura antes y despues). Escribe
.orquestar/medicion/ola-<id>.json. Con la misma ola en --modo serie se compara costo y tiempo de las dos formas.
Guarda de archivos: Antigravity la recibe en cada copia (.agents/hooks.json); los bots de Claude cargan el plugin de
foreman (--plugin-dir); Codex solo si el usuario registro y confio en los hooks (plugins/foreman/codex/README.md).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cuota  # noqa: E402
import enrutar  # noqa: E402
import modelos  # noqa: E402
import registro  # noqa: E402

RAIZ_FOREMAN = Path(__file__).resolve().parents[2]
LECTORES = {"claude": cuota.claude, "codex": lambda: cuota.codex(refrescar=True),
            "antigravity": lambda: cuota.antigravity(refrescar=True)}


def validar(plan, modo):
    """Errores del plan (lista vacia = sirve)."""
    pasos, errores, vistos, duenos = plan.get("pasos") or [], [], set(), {}
    if not pasos:
        return ["el plan no trae pasos"]
    for p in pasos:
        pid = p.get("id", "")
        if not pid or not all(c.isalnum() or c in "-_" for c in pid):
            errores.append(f"id invalido: {pid!r} (letras, numeros, - y _)")
        if pid in vistos:
            errores.append(f"id repetido: {pid}")
        vistos.add(pid)
        if p.get("rol") not in ("scout", "builder", "arquitecto"):
            errores.append(f"{pid}: rol debe ser scout, builder o arquitecto")
        if not p.get("encargo"):
            errores.append(f"{pid}: falta encargo")
        if p.get("rol") == "builder" and not p.get("archivos"):
            errores.append(f"{pid}: un builder necesita archivos asignados")
        for a in p.get("archivos") or []:
            if modo == "paralelo" and a in duenos:
                errores.append(f"{a} esta en {duenos[a]} y en {pid}: en paralelo cada archivo tiene un solo dueno")
            duenos.setdefault(a, pid)
    return errores


def asignar(paso, est, habilitados, instalados, cat):
    """Proveedor, modelo y esfuerzo del paso: lo que pidio el usuario o lo que decide el enrutador."""
    if paso.get("modelo"):
        return enrutar.forzar(paso["rol"], paso["modelo"], est, habilitados, instalados, cat)
    return enrutar.elegir(paso["rol"], paso.get("dificultad", "media"), est, habilitados, instalados,
                          confirmada=paso.get("dificultad") == "alta")


def encargo(paso):
    texto = paso["encargo"].strip()
    if paso.get("archivos"):
        texto += "\nARCHIVOS: " + ", ".join(paso["archivos"])
    if paso.get("verificar"):
        texto += "\nVERIFICAR: " + paso["verificar"]
    return texto + "\nAl terminar, deja un traspaso corto con lo hecho y lo pendiente."


def comando(a, wt, texto, verificar=None):
    """Lista de argumentos y texto para stdin (o None) segun el proveedor."""
    prov, modelo, esfuerzo = a["proveedor"], a["modelo"], a.get("esfuerzo")
    if prov == "claude":
        # Claude sin sandbox: solo lectura, edicion y el comando exacto de verificacion; nada mas de la terminal.
        cmd = ["claude", "-p", "--output-format", "json", "--model", modelo, "--permission-mode", "acceptEdits",
               "--plugin-dir", str(RAIZ_FOREMAN / "plugins" / "foreman"),  # hooks de turnos y guarda
               "--allowedTools", "Read", "Glob", "Grep", *([f"Bash({verificar})"] if verificar else [])]
        return cmd + (["--effort", esfuerzo] if esfuerzo else []) + ["--", texto], None
    if prov == "codex":
        cmd = ["codex", "exec", "--json", "--skip-git-repo-check", "-m", modelo, "--sandbox", "workspace-write", "-C", str(wt)]
        return cmd[:2] + (["-c", f"model_reasoning_effort={esfuerzo}"] if esfuerzo else []) + cmd[2:] + ["-"], texto
    return ["agy", "--model", modelo, "--sandbox", "--output-format", "json", "-p", texto], None


def uso(prov, salida):
    try:
        if prov == "claude":
            return registro.de_claude(json.loads(salida))
        if prov == "antigravity":
            return registro.de_antigravity(json.loads(salida[salida.index("{"):]))
        for linea in salida.splitlines():
            if linea.startswith("{") and json.loads(linea).get("type") == "thread.started":
                return registro.de_codex(registro.buscar_sesion_codex(json.loads(linea)["thread_id"]))
        raise ValueError("codex exec no informo thread.started")
    except (ValueError, KeyError, FileNotFoundError) as error:
        return registro._vacio(prov) | {"error": True, "detalle": str(error)[:200]}


def resumir(filas, pared, antes, despues):
    total = {k: sum(f.get(k) or 0 for f in filas) for k in registro.CAMPOS}
    consumo = {}
    for prov in antes:
        consumo[prov] = {}
        for k in ("5h", "semana"):
            a, d = antes[prov][k]["queda"], despues[prov][k]["queda"]
            consumo[prov][k] = round(a - d, 1) if a is not None and d is not None and d <= a else None
    suma = round(sum(f["duracion_s"] for f in filas), 1)
    return {"pasos": len(filas), "resueltos_sin_error": sum(1 for f in filas if f["codigo"] == 0 and not f.get("error")),
            "duracion_pared_s": pared, "suma_duraciones_s": suma,
            "aceleracion": round(suma / pared, 2) if pared else None, "tokens": total, "cuota_gastada": consumo}


def instalar_guarda_agy(wt):
    """Registra los hooks de foreman para Antigravity en la copia (solo actuan con FOREMAN_ROL)."""
    plantilla = (RAIZ_FOREMAN / "plugins/foreman/antigravity/hooks.json").read_text(encoding="utf-8")
    hook = (RAIZ_FOREMAN / "core/foreman/hook_antigravity.py").as_posix()
    texto = plantilla.replace("../../../core/foreman/hook_antigravity.py", hook).replace('"python ', f'"{Path(sys.executable).as_posix()} ')
    (wt / ".agents").mkdir(exist_ok=True)
    (wt / ".agents" / "hooks.json").write_text(texto, encoding="utf-8")


def compartir(repo, wt, rutas):
    """Enlaza carpetas del repo (p. ej. node_modules) dentro de la copia: junction en Windows, symlink en el resto."""
    for rel in rutas:
        origen, destino = repo / rel, wt / rel
        if not origen.is_dir() or destino.exists():
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(destino), str(origen)], capture_output=True, check=True)
        else:
            destino.symlink_to(origen, target_is_directory=True)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--modo", choices=("paralelo", "serie"), default="paralelo")
    ap.add_argument("--proveedores", default="claude,codex,antigravity")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    errores = validar(plan, a.modo)
    if errores:
        sys.exit("plan invalido:\n- " + "\n- ".join(errores))
    repo = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())
    habilitados = {p.strip() for p in a.proveedores.split(",") if p.strip()}
    instalados = {p for p, exe in enrutar.CLI.items() if shutil.which(exe)}
    cat = modelos.catalogo()
    antes = {p: LECTORES[p]() for p in habilitados}
    ola = datetime.now().strftime("%Y%m%d-%H%M%S")
    pasos = []
    for paso in plan["pasos"]:
        asig = asignar(paso, antes | {p: cuota._sin_dato("no habilitado") for p in enrutar.CLI if p not in habilitados},
                       habilitados, instalados, cat)
        if not asig.get("proveedor"):
            sys.exit(f"{paso['id']}: sin proveedor ({asig.get('aviso')})")
        wt = repo / ".orquestar" / "ola" / f"{ola}-{paso['id']}"
        subprocess.run(["git", "worktree", "add", "-q", str(wt), "-b", f"ola/{ola}-{paso['id']}"], cwd=repo, check=True)
        compartir(repo, wt, plan.get("compartir") or [])
        if asig["proveedor"] == "antigravity":
            instalar_guarda_agy(wt)
        pasos.append((paso, asig, wt))

    entorno = lambda rol: os.environ | {"FOREMAN_ROL": rol}
    filas, inicio = [], time.monotonic()

    def lanzar(paso, asig, wt):
        cmd, stdin = comando(asig, wt, encargo(paso), paso.get("verificar"))
        cmd[0] = shutil.which(cmd[0]) or cmd[0]
        log = open(wt.parent / f"{wt.name}.log", "w", encoding="utf-8")
        proc = subprocess.Popen(cmd, cwd=wt, env=entorno(paso["rol"]), stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", errors="replace")
        if stdin:
            proc.stdin.write(stdin)
            proc.stdin.close()
        return proc, time.monotonic(), log

    def cerrar(paso, asig, wt, proc, t0, log):
        try:
            salida, _ = proc.communicate(timeout=max(1, a.timeout - (time.monotonic() - t0)))
            codigo = proc.returncode
        except subprocess.TimeoutExpired:
            proc.kill()
            salida, codigo = "", None
        log.close()
        (wt.parent / f"{wt.name}.salida").write_text(salida, encoding="utf-8")
        filas.append({"id": paso["id"], "rol": paso["rol"], "proveedor": asig["proveedor"], "modelo": asig["modelo"],
                      "esfuerzo": asig.get("esfuerzo"), "elegido_por": asig.get("elegido_por", "enrutador"),
                      "rama": f"ola/{ola}-{paso['id']}", "codigo": codigo, "duracion_s": round(time.monotonic() - t0, 1),
                      **{k: v for k, v in uso(asig["proveedor"], salida).items() if k not in ("proveedor",)}})

    if a.modo == "paralelo":
        corriendo = [(p, asig, wt, *lanzar(p, asig, wt)) for p, asig, wt in pasos]
        for args in corriendo:
            cerrar(*args)
    else:
        for p, asig, wt in pasos:
            cerrar(p, asig, wt, *lanzar(p, asig, wt))
    pared = round(time.monotonic() - inicio, 1)
    despues = {p: LECTORES[p]() for p in habilitados}
    informe = {"ola": ola, "modo": a.modo, "plan": str(Path(a.plan).resolve()), "pasos": filas,
               "resumen": resumir(filas, pared, antes, despues)}
    salida = repo / ".orquestar" / "medicion" / f"ola-{ola}.json"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    r = informe["resumen"]
    for f in filas:
        print(f"{f['id']:16} {f['proveedor']:11} {f['modelo']:26} {f['duracion_s']:7.1f} s  salida {f['salida']:>7}"
              f"  codigo {f['codigo']}{'  ERROR' if f.get('error') else ''}")
    print(f"ola {ola} ({a.modo}): pared {r['duracion_pared_s']} s, suma {r['suma_duraciones_s']} s, "
          f"x{r['aceleracion']}; tokens de salida {r['tokens']['salida']}; cuota {json.dumps(r['cuota_gastada'])}")
    print(f"medicion: {salida}\nramas para revisar e integrar: " + ", ".join(f["rama"] for f in filas))


if __name__ == "__main__":
    main(sys.argv[1:])
