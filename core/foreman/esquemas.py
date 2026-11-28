"""Carga los esquemas de core/esquemas y valida datos contra ellos, sin dependencias externas.

shortcut: implementa solo el subconjunto de JSON Schema que usan nuestros esquemas (type, required,
properties, additionalProperties: false, items, maxItems, minLength, maxLength, pattern); ampliar si
un esquema nuevo usa otra palabra clave.
"""
import json
import re
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "esquemas"
_TIPOS = {"object": dict, "array": list, "string": str}


def cargar(nombre: str) -> dict:
    return json.loads((DIR / f"{nombre}.schema.json").read_text(encoding="utf-8"))


def validar(dato, esq: dict, ruta: str = "") -> list[str]:
    """Devuelve la lista de errores; vacia si el dato cumple."""
    donde = ruta or "raiz"
    tipo = esq.get("type")
    if tipo and not isinstance(dato, _TIPOS[tipo]):
        return [f"{donde}: se esperaba {tipo}"]
    errores = []
    if tipo == "object":
        props = esq.get("properties", {})
        errores += [f"{ruta + '.' if ruta else ''}{k}: falta" for k in esq.get("required", []) if k not in dato]
        for k, v in dato.items():
            sub = f"{ruta}.{k}" if ruta else k
            if k in props:
                errores += validar(v, props[k], sub)
            elif esq.get("additionalProperties") is False:
                errores.append(f"{sub}: campo no permitido")
    elif tipo == "array":
        if len(dato) > esq.get("maxItems", len(dato)):
            errores.append(f"{donde}: mas de {esq['maxItems']} elementos")
        for i, x in enumerate(dato):
            errores += validar(x, esq.get("items", {}), f"{ruta}[{i + 1}]")
    elif tipo == "string":
        if len(dato) < esq.get("minLength", 0):
            errores.append(f"{donde}: vacio")
        if len(dato) > esq.get("maxLength", len(dato)):
            errores.append(f"{donde}: mas de {esq['maxLength']} caracteres")
        if "pattern" in esq and not re.search(esq["pattern"], dato):
            errores.append(f"{donde}: formato invalido; {esq.get('description', esq['pattern'])}")
    return errores
