Trabajas en el repositorio more-itertools (la carpeta actual).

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
