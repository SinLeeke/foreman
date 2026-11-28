"""Valida un traspaso en markdown contra core/esquemas/traspaso.schema.json.

  python traspaso.py validar <archivo.md>    salida 0 = valido; 1 = invalido (una linea por error)

Formato (plantilla en core/plantillas/traspaso.md):
  # Traspaso <id>              opcional, solo como primera linea
  ## Hecho | ## Pendiente | ## Decisiones | ## Descartado | ## Dudas    cada una con "- elemento"
  ## Evidencia                 "- comando: ...", "- resultado: ...", "- diff: +N -M"
Las 6 secciones son obligatorias (pueden quedar sin elementos, salvo Evidencia).
Cualquier otra linea es texto libre y se rechaza. Maximo 25 lineas no vacias.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import esquemas  # noqa: E402

MAX_LINEAS = 25
SECCIONES = ("hecho", "pendiente", "decisiones", "descartado", "dudas", "evidencia")


def leer(texto: str) -> tuple[dict, list[str]]:
    """Convierte el markdown en el dato del esquema. Devuelve (dato, errores de formato)."""
    lineas = [(n, l.rstrip()) for n, l in enumerate(texto.splitlines(), 1) if l.strip()]
    errores = [f"{len(lineas)} lineas no vacias; el tope es {MAX_LINEAS}"] if len(lineas) > MAX_LINEAS else []
    dato, actual = {}, None
    for i, (n, l) in enumerate(lineas):
        if i == 0 and l.startswith("# "):
            continue
        if l.startswith("## "):
            actual = l[3:].strip().lower()
            if actual not in SECCIONES:
                errores.append(f"linea {n}: seccion desconocida '{l[3:].strip()}'")
                actual = ""  # sus elementos no se reportan otra vez
            elif actual in dato:
                errores.append(f"linea {n}: seccion repetida '{l[3:].strip()}'")
            else:
                dato[actual] = {} if actual == "evidencia" else []
            continue
        if actual == "":
            continue
        if actual is None or not l.startswith("- "):
            errores.append(f"linea {n}: texto libre fuera de los campos; usa '- elemento' bajo una seccion")
            continue
        item = l[2:].strip()
        if actual != "evidencia":
            dato[actual].append(item)
            continue
        clave, sep, valor = item.partition(":")
        clave = clave.strip().lower()
        if not sep:
            errores.append(f"linea {n}: en Evidencia usa '- clave: valor' (comando, resultado, diff)")
        elif clave in dato["evidencia"]:
            errores.append(f"linea {n}: evidencia '{clave}' repetida")
        else:
            dato["evidencia"][clave] = valor.strip()
    return dato, errores


def validar(texto: str) -> list[str]:
    dato, errores = leer(texto)
    return errores + esquemas.validar(dato, esquemas.cargar("traspaso"))


def main(argv):
    if len(argv) != 2 or argv[0] != "validar":
        sys.exit(__doc__)
    # utf-8-sig: Set-Content -Encoding UTF8 de PowerShell 5.1 agrega BOM.
    errores = validar(Path(argv[1]).read_text(encoding="utf-8-sig"))
    for e in errores:
        print(e)
    if errores:
        sys.exit(1)
    print("ok")


if __name__ == "__main__":
    main(sys.argv[1:])
