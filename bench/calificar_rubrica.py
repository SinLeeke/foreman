"""Rubrica ciega de bench/complejo_sqlite/rubric.txt sobre los parches finales, con tres jueces que no compiten.

  python bench/calificar_rubrica.py

Los parches se anonimizan (A-F al azar, rutas relativas, solo .py de durableq/ y tests/). Jueces: Opus 5.5 high
(Claude), GPT-6.2 Astra high (Codex) y Gemini 4 Carbon high (agy), uno por empresa para no favorecer a la propia
familia. Puntaje final por parche = mediana de los tres jueces.
"""
import json
import random
import re
import shutil
import statistics
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RES = RAIZ / "bench" / "resultados"
TMP = Path(tempfile.gettempdir())
FUENTES = {
    "sol-xhigh": RES / "complejo/bb28c113243548f19376ca71f5edb092/sol-xhigh/first/after/source",
    "sol-medium": RES / "complejo/bb28c113243548f19376ca71f5edb092/sol-medium/first/after/source",
    "terra-medium": RES / "complejo/bb28c113243548f19376ca71f5edb092/terra-medium/first/after/source",
    "neon-medium": TMP / "foreman-otros-fsnvwqj0/neon-medium",
    "hydrogen-medium": TMP / "foreman-otros-fsnvwqj0/hydrogen-medium",
    "sonnet-high": TMP / "foreman-otros-i9sns812/sonnet-high",
}
BASE = RAIZ / "bench" / "complejo_sqlite" / "scaffold"
PROMPT = """Eres juez ciego. En esta carpeta hay rubric.txt (rubrica de 10 puntos), README.md (contrato de la tarea)
y seis parches A.patch a F.patch, cada uno con la solucion de un participante distinto sobre la misma base.
Lee los tres documentos y los seis parches completos. Para cada parche otorga 1 o 0 en cada uno de los 10 puntos
de la rubrica, en orden, solo con evidencia concreta en el codigo o las pruebas del parche. No modifiques archivos.
Responde SOLO con un JSON, sin texto alrededor, con esta forma:
{"A": {"puntos": [1,0,1,1,0,1,1,1,0,1], "evidencia": ["archivo:linea o motivo por punto", ...]}, "B": {...}, ...}"""
JUECES = {
    "opus-high": ["claude", "--model", "opus", "--effort", "high", "--allowedTools", "Read", "Glob", "Grep",
                  "--setting-sources", "project,local", "--strict-mcp-config", "--disable-slash-commands",
                  "--no-session-persistence", "--output-format", "json", "-p", PROMPT],
    "astra-high": ["codex", "exec", "-m", "gpt-6.2-astra", "-c", 'model_reasoning_effort="high"', "-s", "read-only",
                   "--skip-git-repo-check", "--output-last-message", "astra.txt", PROMPT],
    "carbon-high": ["agy", "--model", "gemini-4-carbon-high", "--sandbox", "--disable-slash-commands",
                    "--output-format", "json", "-p", PROMPT],
}


def arbol(origen, destino):
    for archivo in origen.rglob("*.py"):
        rel = archivo.relative_to(origen)
        if rel.parts[0] in ("durableq", "tests") and "__pycache__" not in rel.parts:
            (destino / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(archivo, destino / rel)


def respuesta(juez, salida, carpeta):
    if juez == "astra-high":
        texto = (carpeta / "astra.txt").read_text(encoding="utf-8")
    else:
        datos = json.loads(salida[salida.index("{"):])
        texto = datos.get("result") or datos.get("response") or ""
    return json.loads(re.search(r"\{.*\}", texto, re.S).group(0))


def juzgar(juez, carpeta):
    cmd = JUECES[juez]
    p = subprocess.run([shutil.which(cmd[0]), *cmd[1:]], cwd=carpeta, capture_output=True, text=True,
                       encoding="utf-8", timeout=1800)
    (carpeta / f"{juez}.salida.txt").write_text(p.stdout + p.stderr, encoding="utf-8")
    try:
        return respuesta(juez, p.stdout, carpeta)
    except (ValueError, AttributeError, OSError) as error:
        return {"error": str(error)}


def main():
    nombres = list(FUENTES)
    random.shuffle(nombres)
    mapa = dict(zip("ABCDEF", nombres))
    carpeta = Path(tempfile.mkdtemp(prefix="foreman-rubrica-"))
    arbol(BASE, carpeta / "_base")
    for letra, nombre in mapa.items():
        arbol(FUENTES[nombre], carpeta / letra)
        p = subprocess.run(["git", "diff", "--no-index", "--src-prefix=a/", "--dst-prefix=b/", "_base", letra],
                           cwd=carpeta, capture_output=True, text=True, encoding="utf-8")
        parche = re.sub(rf"([ab]/)(_base|{letra})/", r"\1", p.stdout)
        assert parche.strip(), f"parche vacio para {letra}"
        (carpeta / f"{letra}.patch").write_text(parche, encoding="utf-8")
        shutil.rmtree(carpeta / letra)
    shutil.rmtree(carpeta / "_base")
    shutil.copy2(RAIZ / "bench/complejo_sqlite/rubric.txt", carpeta)
    shutil.copy2(BASE / "README.md", carpeta)
    delatores = [f.name for f in carpeta.glob("*.patch")
                 if re.search(r"codex|claude|gemini|anthropic|openai|sonnet|neon|hydrogen|terra|\bsol\b",
                              f.read_text(encoding="utf-8"), re.I)]
    with ThreadPoolExecutor(3) as pool:
        votos = dict(zip(JUECES, pool.map(lambda j: juzgar(j, carpeta), JUECES)))
    tabla = {}
    for letra, nombre in mapa.items():
        por_juez = {j: sum(v[letra]["puntos"]) for j, v in votos.items() if letra in v}
        tabla[nombre] = {"letra": letra, "por_juez": por_juez,
                         "mediana": statistics.median(por_juez.values()) if por_juez else None}
    salida = RES / "rubrica-complejo-2026-11-27.json"
    salida.write_text(json.dumps({"carpeta": str(carpeta), "mapa": mapa, "posibles_delatores": delatores,
                                  "tabla": tabla, "votos": votos}, ensure_ascii=False, indent=2), encoding="utf-8")
    for nombre, fila in sorted(tabla.items(), key=lambda x: -(x[1]["mediana"] or 0)):
        print(f"{nombre:16} {fila['letra']} mediana={fila['mediana']} {fila['por_juez']}")
    print("delatores:", delatores, "| errores:", {j: v["error"] for j, v in votos.items() if "error" in v})


if __name__ == "__main__":
    main()
