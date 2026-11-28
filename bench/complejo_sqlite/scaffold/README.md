# durableq · ampliación a varios trabajadores

La base es una cola SQLite persistente para un trabajador.
Amplía el paquete para que varios procesos puedan usar el mismo archivo.
Usa Python 3.12 y su biblioteca estándar (SQLite 3.35 o posterior).
La API pública vive en `durableq`, con modelos en `models.py`,
excepciones en `errors.py`, persistencia en `store.py`, operaciones en
`queue.py`, ejecución en `worker.py` y CLI en `cli.py`.

## Tipos y validación

- Exporta `Queue`, `Job`, `Worker`, `QueueError`, `InvalidArgument`,
  `IdempotencyConflict` y `SchemaError` desde `durableq`.
- Las tres excepciones específicas heredan de `QueueError`, que hereda de
  `Exception`. `InvalidArgument` también hereda de `ValueError`.
- `Queue(path, *, clock=None)` abre o crea un archivo en un directorio existente.
  Acepta texto no vacío y `os.PathLike` textual. Rechaza NUL y `:memory:`.
  Interpreta la ruta literalmente. SQLite propaga sus errores operativos normales.
- `clock` debe ser invocable sin argumentos. El valor predeterminado es
  `int(time.time())`. `now=None` consulta el reloj una vez por operación
  que necesita tiempo. Un `now` explícito evita esa consulta.
- Los números de control son `int` exactos, sin `bool`. Tiempo y demoras van
  de 0 a 2⁶³−1, IDs y duraciones de 1 a 2⁶³−1, y `max_attempts` de 1 a 100.
  Cada suma que determina un tiempo almacenado debe caber en ese rango.
- La clave es `None` o texto UTF-8 de 1 a 128 caracteres sin NUL. Es literal,
  distingue mayúsculas, y admite espacios. El token de entrada debe ser
  texto ASCII de 1 a 128 caracteres sin NUL. Un token válido en forma pero
  ajeno al lease devuelve `False`.
- Los payloads admiten `None`, `bool`, `int`, `float` finito, `str`,
  listas y diccionarios con claves `str` (tipos exactos, sin ciclos).
  Rigen los límites de profundidad y enteros del conversor JSON de Python.
- Los argumentos inválidos levantan `InvalidArgument` y dejan intactos los
  datos de los trabajos. Una operación fallida revierte todas sus escrituras.
  Se validan los escalares aun para IDs ausentes, tokens ajenos o claves
  repetidas. Las sumas de claim, extend y nack se comprueban solo cuando
  esa operación calcula el tiempo para una transición efectiva.
- Los tiempos se interpretan en una escala de segundos compartida. Quien
  llama suministra relojes coherentes entre procesos. El archivo puede
  reabrirse entre llamadas y los estados y claves sobreviven al reinicio.

## Trabajos y operaciones

`Job` es un dataclass congelado y una instantánea independiente. Conserva
los primeros cinco campos posicionales `id: int`, `payload: JSON`,
`state: str`, `available_at: int`, `token: str | None`. Agrega al final
`key: str | None = None`, `attempts: int = 0`, `max_attempts: int = 3`
y `lease_until: int | None = None`. Los estados son `ready`, `running`,
`done`, `dead` y `cancelled`. Los tres últimos son terminales.
Solo los trabajos `running` guardan token y vencimiento.

- `enqueue(payload, *, key=None, max_attempts=3, delay=0, now=None) -> int`
  crea un trabajo `ready`, disponible en `now + delay`, con cero intentos
  e ID positivo autoincremental. Sin clave, cada llamada crea un trabajo.
  Una clave existente devuelve el mismo ID para un payload equivalente,
  en cualquier estado, sin cambiar parámetros originales. Si difiere,
  levanta `IdempotencyConflict`. Equivalencia significa igualdad de la
  codificación `json.dumps` con claves ordenadas, ASCII escapado,
  separadores compactos y `allow_nan=False`. El orden de objetos se ignora,
  el orden de listas cuenta y, por ejemplo, `1`, `1.0` y `true` difieren.
- `get(job_id) -> Job | None` devuelve el estado almacenado o `None`. No
  consulta el reloj ni cambia leases, incluso si han vencido.
- `claim(*, lease_duration=30, now=None) -> Job | None` procesa primero
  todos los `running` con `now >= lease_until`. Borra token y vencimiento.
  Si agotaron intentos, quedan `dead` con su disponibilidad anterior.
  Los demás vuelven a `ready` con `available_at` igual al vencimiento anterior.
  Después toma el primer `ready` con `available_at <= now`, ordenado por
  `(available_at, id)`. Si no hay candidato devuelve `None` y confirma
  el procesamiento de expirados. Si hay uno, lo pasa a `running`, incrementa
  intentos en uno y emite un token nuevo de 32 caracteres hexadecimales
  minúsculos (UUID4 sin guiones) con `lease_until = now + lease_duration`.
  Procesar vencimientos, elegir y actualizar ocurre en una transacción
  de escritura exclusiva respecto de otros escritores.
- `ack(job_id, token, *, now=None) -> bool` pasa un lease vigente a `done`.
- `nack(job_id, token, *, delay=None, now=None) -> bool` pasa un lease
  vigente a `dead` si agotó intentos. En otro caso vuelve a `ready` en
  `now + delay`. Si delay es `None`, usa `2 ** min(attempts - 1, 6)`.
  Un delay explícito de cero permite tomarlo de inmediato.
- `extend(job_id, token, *, lease_duration, now=None) -> bool` asigna
  `max(lease_until, now + lease_duration)` al lease vigente. Conserva el
  token y los intentos y devuelve `True` aunque el plazo quede igual.
- Las tres operaciones validan en la misma transacción que el trabajo esté
  `running`, que coincida el token y que `now < lease_until`. Si falla
  alguna condición, devuelven `False` sin limpiar ni cambiar el trabajo.
  `ack` y `nack` limpian token y vencimiento al cambiar de estado.
  Las transiciones terminales conservan `available_at` e intentos.
- `cancel(job_id) -> bool` pone `ready` o `running` en `cancelled` y
  limpia el lease, haya vencido o no. Devuelve `True` también si ya estaba
  cancelado y `False` si falta o está `done` o `dead`. No consulta el reloj.
- No hay purga. La entrega puede repetirse al expirar un lease. La cola
  protege transiciones SQLite, sin coordinar efectos externos del handler.

## Migración

La base usa `PRAGMA user_version = 1` y una tabla `jobs` con
`id INTEGER PRIMARY KEY AUTOINCREMENT`, `payload TEXT NOT NULL`,
`state TEXT NOT NULL`, `available_at INTEGER NOT NULL` y `token TEXT`.
Al abrir, versión 0 vacía se inicializa y versión 1 se migra a versión 2.
La inicialización y migración son atómicas incluso con aperturas simultáneas.
Conserva IDs, secuencia de IDs, payloads, disponibilidad y estados `ready`
y `done`. Los `running` heredados vuelven a `ready` sin token. Todos los
heredados empiezan con clave y vencimiento nulos, cero intentos y límite de
tres. El trabajo posterior opera sobre versión 2. Una versión 0 con objetos de
usuario o una versión distinta de 0, 1 y 2 levanta `SchemaError`.
La migración asume una base versión 1 válida y que el ejecutable antiguo se retiró.

## Worker y CLI

`Worker(queue, handler, *, lease_duration=30)` valida que el handler sea
invocable y que la duración sea válida. `run_once() -> int | None` llama
a `claim` con la duración configurada. Si recibe un trabajo llama al
handler con el payload, fuera de la transacción. Llama a `ack` si el handler
retorna normalmente o a `nack` con demora predeterminada si lanza
`Exception`. Devuelve el ID aun si la transición devuelve `False`.
Propaga errores de cola y del handler ajenos a `Exception`.
Si no hay trabajo devuelve `None`. No renueva el lease automáticamente.

`python -m durableq.cli --db RUTA [--now N] [--details] COMANDO`:

| Comando | Opciones |
| --- | --- |
| `enqueue PAYLOAD_JSON` | `--key TEXTO`, `--max-attempts N`, `--delay N` |
| `claim` | `--lease-duration N` |
| `get ID` | |
| `ack ID TOKEN` | |
| `nack ID TOKEN` | `--delay N` |
| `extend ID TOKEN` | `--lease-duration N` obligatorio |
| `cancel ID` | |

Cada éxito imprime un valor JSON en una línea de stdout y sale con código 0.
`get` y `claim` imprimen `null` o un objeto con los cinco campos heredados.
`--details` incluye los nueve campos. Las demás salidas son el ID de
`enqueue` o el booleano de la operación. Los errores de dominio, JSON de
entrada o SQLite salen con código 2 y un objeto en stderr con `error`
(nombre de la clase) y `message` (texto). Los errores de sintaxis de
argumentos usan la salida estándar de error de argparse y código 2.

Ejecuta `python -m unittest discover -s tests -v` dentro de esta carpeta
para comprobar las seis pruebas públicas. Añade pruebas deterministas para
la ampliación. Se puede cambiar la implementación del paquete completo.
