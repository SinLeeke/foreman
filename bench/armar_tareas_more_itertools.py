"""Arma las tareas del banco a partir de commits reales de more-itertools (seccion 6 de la especificacion).

  python bench/armar_tareas_more_itertools.py     (requiere bench/repos/more-itertools clonado)

Por tarea: commit_base (padre del arreglo), pruebas_ocultas/ (archivos de prueba del commit del arreglo),
tarea.md (el error descrito sin pistas de la solucion) y verificar.ps1 (0 resuelta, 1 no, 2 regresion).
"""
import subprocess
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH / "repos" / "more-itertools"

VERIFICAR = r"""# Generado por bench/armar_tareas_more_itertools.py. Recibe la carpeta de trabajo.
# 0 = resuelta, 1 = no resuelta (fallan las pruebas ocultas), 2 = regresion (fallan las que ya existian).
param([Parameter(Mandatory)][string]$Trabajo)
Copy-Item -Recurse -Force (Join-Path $PSScriptRoot 'pruebas_ocultas\*') $Trabajo
function Probar([string[]]$Pruebas) {{
    $err = Join-Path $env:TEMP "foreman-verificar-$PID.txt"
    $p = Start-Process python -ArgumentList (@('-m', 'unittest') + $Pruebas) -WorkingDirectory $Trabajo `
        -NoNewWindow -PassThru -RedirectStandardError $err
    $null = $p.Handle  # sin esto PowerShell 5.1 pierde el codigo de salida
    if (-not $p.WaitForExit(300000)) {{ $p.Kill(); return 1 }}  # una solucion que se cuelga no esta resuelta
    Remove-Item $err -ErrorAction SilentlyContinue
    return $p.ExitCode
}}
if ((Probar @({f2p})) -ne 0) {{ exit 1 }}
if ((Probar @()) -ne 0) {{ exit 2 }}
exit 0
"""

TAREAS = {
    "mi-bucket": {
        "arreglo": "2b8d5cd",
        "f2p": ["tests.test_more.BucketTests.test_in_does_not_add_key",
                "tests.test_more.BucketTests.test_getitem_miss_does_not_add_key",
                "tests.test_more.BucketTests.test_in_does_not_add_key_with_validator",
                "tests.test_more.BucketTests.test_keys_are_only_those_seen"],
        "enunciado": """Trabajas en el repositorio more-itertools (la carpeta actual).

Hay un error en `more_itertools.bucket`: consultar una clave que no existe hace que esa clave
aparezca despues entre las claves del bucket. Ejemplo:

```python
from more_itertools import bucket
s = bucket([10, 20, 11, 21], key=lambda x: 10 * (x // 10))
30 in s        # False, correcto
set(s)         # {10, 20, 30}: aparece 30 aunque ningun elemento tiene esa clave
```

Pasa lo mismo al pedir `s[30]` y tambien cuando el bucket tiene `validator`. Despues de cualquier
consulta, iterar el bucket debe dar solo las claves de elementos que realmente aparecieron.

Arregla el error en el codigo de la libreria, sin cambiar su API publica. Las pruebas se ejecutan
con `python -m unittest tests.test_more`.
""",
    },
    "mi-numeric-range": {
        "arreglo": "dc2664b",
        "f2p": ["tests.test_more.NumericRangeTests.test_contains_items_with_inexact_step",
                "tests.test_more.NumericRangeTests.test_contains_non_items_with_inexact_step",
                "tests.test_more.NumericRangeTests.test_len_matches_iteration"],
        "enunciado": """Trabajas en el repositorio more-itertools (la carpeta actual).

Hay un error en `more_itertools.numeric_range` cuando el paso no es exacto en punto flotante
(por ejemplo 0.1): el rango no es consistente con los elementos que produce al iterarlo.

```python
from more_itertools import numeric_range
r = numeric_range(0.0, 1.0, 0.1)
list(r)        # [0.0, 0.1, 0.2, 0.30000000000000004, 0.4, 0.5, ...]
0.5 in r       # False, aunque 0.5 es uno de los elementos que produce
r.index(0.5)   # ValueError

r = numeric_range(4.51, 10.375, 0.255)
len(r)         # 24, pero al iterarlo produce 23 elementos
r[len(r) - 1]  # 10.375, un valor que el rango nunca produce
```

Haz que `len()`, `in`, `index()`, `count()` y el acceso por posicion coincidan siempre con los
elementos que el rango produce al iterarlo, y que los valores que no produce no sean miembros.
Con tipos exactos (enteros, Fraction, Decimal) el comportamiento no debe cambiar. Las pruebas se
ejecutan con `python -m unittest tests.test_more`.
""",
    },
    "mi-peekable": {
        "arreglo": "e6ce1b0",
        "f2p": ["tests.test_more.PeekableTests.test_slicing_negative_step_omitted_stop"],
        # El count() infinito de la prueba original llenaria la memoria si el codigo no esta arreglado.
        "reemplazos": [("p_inf = mi.peekable(count())", "p_inf = mi.peekable(islice(count(), 10**6))")],
        "enunciado": """Trabajas en el repositorio more-itertools (la carpeta actual).

Hay un error en `more_itertools.peekable`: al cortar con paso negativo y sin indicar el final
(por ejemplo `p[5::-1]`), consume y guarda en su cache TODO el iterable, aunque para ese corte
solo necesita los elementos hasta el indice de inicio. Con un iterable infinito, `p[4::-2]`
nunca termina.

```python
from itertools import count
from more_itertools import peekable
p = peekable(iter(range(100)))
p[5::-1]       # [5, 4, 3, 2, 1, 0], correcto, pero deja los 100 elementos en cache
next(p)        # 0
```

Haz que ese tipo de corte consuma solo lo necesario, con el mismo resultado que el corte de una
lista y sin cambiar el comportamiento de los demas cortes. Las pruebas se ejecutan con
`python -m unittest tests.test_more`.
""",
    },
}


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def main():
    for nombre, t in TAREAS.items():
        carpeta = BENCH / "tareas" / nombre
        (carpeta / "pruebas_ocultas" / "tests").mkdir(parents=True, exist_ok=True)
        base = git("rev-parse", f"{t['arreglo']}^").decode().strip()
        (carpeta / "commit_base").write_text(base + "\n", encoding="utf-8")
        prueba = git("show", f"{t['arreglo']}:tests/test_more.py").decode("utf-8")
        for viejo, nuevo in t.get("reemplazos", []):
            assert prueba.count(viejo) == 1, viejo
            prueba = prueba.replace(viejo, nuevo)
        (carpeta / "pruebas_ocultas" / "tests" / "test_more.py").write_text(prueba, encoding="utf-8", newline="\n")
        (carpeta / "tarea.md").write_text(t["enunciado"], encoding="utf-8")
        f2p = ", ".join(f"'{x}'" for x in t["f2p"])
        (carpeta / "verificar.ps1").write_text(VERIFICAR.format(f2p=f2p), encoding="utf-8")
        print(f"{nombre}: base {base[:8]}, arreglo {t['arreglo']}, {len(t['f2p'])} pruebas ocultas")


if __name__ == "__main__":
    main()
