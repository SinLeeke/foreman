"""Elige proveedor y modelo para un rol segun la dificultad y la cuota que queda.

  python enrutar.py <scout|builder|arquitecto> [--dificultad baja|media|alta] [--confirmada]
                    [--proveedores claude,codex,antigravity] [--modelo proveedor:modelo[:esfuerzo]]

Eleccion del usuario: --modelo, o la opcion modelo_<rol> del plugin (CLAUDE_PLUGIN_OPTION_MODELO_<ROL>), manda
sobre la tabla. Se valida contra lo que ofrece cada CLI (python modelos.py los lista); con poca cuota se usa igual,
con aviso, porque la pidio el usuario.

Reglas (especificacion 5.4):
  scout      siempre dificultad baja
  builder    baja: GPT-6 Luna o Gemini Hydrogen low; Haiku solo si ambos quedan descartados
             media: GPT-6.1 Terra, Gemini Hydrogen o Sonnet
             alta: Opus o GPT-6.2 Sol, solo con --confirmada (falla comprobada o a pedido)
  arquitecto Opus, GPT-6.2 Astra o Gemini Neon high (el jefe solo lo llama tras una falla comprobada)
Entre los candidatos gana el que tiene mas cuota relativa restante (el minimo entre 5 h y semana);
en empate, el orden de la tabla. Se excluye a quien tenga menos de 15 % en 5 h o de 10 % en la semana,
no este habilitado o no tenga la CLI instalada.
Salida: JSON con proveedor, modelo, esfuerzo, queda, descartados y aviso.
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cuota  # noqa: E402
import modelos  # noqa: E402

# shortcut: umbrales de la especificacion [O]; calibrar con las mediciones del banco.
UMBRAL_5H, UMBRAL_SEMANA = 15, 10
CLI = {"claude": "claude", "codex": "codex", "antigravity": "agy"}

# (proveedor, modelo, esfuerzo). Nombres verificados en esta instalacion el 27-11-2026; en agy el esfuerzo
# va dentro del nombre del modelo.
CANDIDATOS = {
    # 3.8 Flash y Argon salen de Antigravity; Terra primero en media: 50/50 y rubrica 9/10 con ~1 % de cuota
    # en la tarea durableq (bench/resultados/rubrica-complejo-2026-11-27.json).
    "baja": [("codex", "gpt-6-luna", "low"), ("antigravity", "gemini-4-hydrogen-low", None)],
    "media": [("codex", "gpt-6.1-terra", "medium"), ("antigravity", "gemini-4-hydrogen-medium", None),
              ("claude", "sonnet", "medium")],
    "alta": [("claude", "opus", "medium"), ("codex", "gpt-6.2-sol", "medium")],
    "arquitecto": [("claude", "opus", "medium"), ("codex", "gpt-6.2-astra", "medium"),
                   ("antigravity", "gemini-4-neon-high", None)],
}
# Solo si todos los candidatos del nivel quedan descartados (la especificacion no pone a Haiku en baja).
RESERVA = {"baja": [("claude", "haiku", None)]}


def _motivo_exclusion(prov, datos, habilitados, instalados):
    if prov not in habilitados:
        return "no habilitado"
    if prov not in instalados:
        return "CLI no instalada"
    cinco, semana = datos["5h"]["queda"], datos["semana"]["queda"]
    if cinco is not None and cinco < UMBRAL_5H:
        return f"queda {cinco:g}% en 5 h (< {UMBRAL_5H}%)"
    if semana is not None and semana < UMBRAL_SEMANA:
        return f"queda {semana:g}% en la semana (< {UMBRAL_SEMANA}%)"
    return None


def elegir(rol, dificultad, est, habilitados, instalados, confirmada=False):
    if rol == "scout":
        nivel = "baja"
    elif rol == "arquitecto":
        nivel = "arquitecto"
    elif dificultad == "alta" and not confirmada:
        return {"rol": rol, "dificultad": dificultad, "proveedor": None, "descartados": [],
                "aviso": "dificultad alta solo con falla comprobada o a pedido: repite con --confirmada"}
    else:
        nivel = dificultad
    descartados = []
    for lista in (CANDIDATOS[nivel], RESERVA.get(nivel, [])):
        validos = []
        for orden, (prov, modelo, esfuerzo) in enumerate(lista):
            motivo = _motivo_exclusion(prov, est[prov], habilitados, instalados)
            if motivo:
                descartados.append(f"{prov} ({modelo}): {motivo}")
            else:
                queda = est[prov]["queda"]
                # Sin dato de cuota no se excluye, pero va despues de los que si informan.
                validos.append(((queda if queda is not None else -1), -orden, prov, modelo, esfuerzo))
        if validos:
            break
    salida = {"rol": rol, "dificultad": "alta" if nivel == "arquitecto" else nivel, "descartados": descartados}
    if not validos:
        return salida | {"proveedor": None, "aviso": "ningun proveedor habilitado tiene cuota suficiente"}
    queda, _, prov, modelo, esfuerzo = max(validos)
    return salida | {"proveedor": prov, "modelo": modelo, "esfuerzo": esfuerzo,
                     "queda": None if queda < 0 else queda}


def forzar(rol, spec, est, habilitados, instalados, cat):
    """La eleccion del usuario para un rol; si no sirve, proveedor None y el motivo (sin elegir otro a escondidas)."""
    salida = {"rol": rol, "elegido_por": "usuario", "descartados": []}
    try:
        prov, modelo, esfuerzo = modelos.interpretar(spec)
    except ValueError as error:
        return salida | {"proveedor": None, "aviso": str(error)}
    motivo = ("no habilitado" if prov not in habilitados else "CLI no instalada" if prov not in instalados
              else modelos.validar(prov, modelo, esfuerzo, cat))
    if motivo:
        return salida | {"proveedor": None, "aviso": f"{spec}: {motivo}"}
    salida |= {"proveedor": prov, "modelo": modelo, "esfuerzo": esfuerzo, "queda": est[prov]["queda"]}
    poca = _motivo_exclusion(prov, est[prov], habilitados, instalados)
    return salida | ({"aviso": f"lo pediste igual, pero a {prov} le {poca}"} if poca else {})


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rol", choices=("scout", "builder", "arquitecto"))
    ap.add_argument("--dificultad", choices=("baja", "media", "alta"), default="media")
    ap.add_argument("--confirmada", action="store_true")
    ap.add_argument("--proveedores", default="claude,codex,antigravity")
    ap.add_argument("--modelo", help="proveedor:modelo[:esfuerzo], p. ej. codex:gpt-6.2-sol:high o antigravity:gemini-4-neon-high")
    a = ap.parse_args(argv)
    habilitados = {p.strip() for p in a.proveedores.split(",") if p.strip()}
    instalados = {p for p, exe in CLI.items() if shutil.which(exe)}
    lectores = {"claude": cuota.claude, "codex": cuota.codex, "antigravity": cuota.antigravity}
    est = {p: leer() if p in habilitados else cuota._sin_dato("no habilitado") for p, leer in lectores.items()}
    spec = a.modelo or os.environ.get(f"CLAUDE_PLUGIN_OPTION_MODELO_{a.rol.upper()}", "").strip()
    if spec:
        print(json.dumps(forzar(a.rol, spec, est, habilitados, instalados, modelos.catalogo())))
    else:
        print(json.dumps(elegir(a.rol, a.dificultad, est, habilitados, instalados, a.confirmada)))


if __name__ == "__main__":
    main(sys.argv[1:])
