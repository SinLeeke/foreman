Trabajas en el repositorio more-itertools (la carpeta actual).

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
