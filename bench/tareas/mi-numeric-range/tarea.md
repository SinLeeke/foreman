Trabajas en el repositorio more-itertools (la carpeta actual).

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
