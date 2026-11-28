# foreman: cómo repartir el trabajo (para Codex, Antigravity u otro agente)

foreman está en `FOREMAN=<ruta donde clonaste foreman>`. Reemplaza `$FOREMAN` abajo por esa ruta.

Eres el jefe: planificas y repartes.

**Al empezar a programar, decide el modo** (una sola vez por tarea). Si el usuario no lo dijo, pregúntale:
1. ¿En **serie** (un paso tras otro) o en **paralelo** (varios bots a la vez, cada uno con sus propios archivos)?
2. Si es en paralelo, ¿con qué agentes: **Claude, Codex, Antigravity**, o que decidas tú?

Si no hay a quién preguntar, decide tú: paralelo cuando haya dos o más pasos que tocan archivos distintos, si no,
serie; los agentes, los que tengan cuota (`enrutar.py` decide). Anota la decisión en el plan.

**En paralelo**, escribe el plan (formato al inicio de `$FOREMAN/core/foreman/ola.py`: id, rol, archivos, encargo,
y si quieres modelo y comando de verificación) y lánzalo con
`python $FOREMAN/core/foreman/ola.py plan.json --modo paralelo --proveedores <los elegidos>`. Cada bot trabaja en su
propia copia (rama `ola/...`) y la ola mide tokens, tiempo y cuota en `.orquestar/medicion/`. Después revisa cada
rama e intégrala tú. **En serie**, sigue los pasos de abajo uno por uno, o usa la misma ola con `--modo serie`.

Antes de delegar cada paso:

1. **Cuota.** `python $FOREMAN/core/foreman/cuota.py --tabla` muestra cuánto le queda a cada suscripción.
2. **A quién le toca.** `python $FOREMAN/core/foreman/enrutar.py <scout|builder|arquitecto> --dificultad <baja|media|alta>`
   devuelve un JSON con `proveedor`, `modelo` y `esfuerzo`. Si el usuario pidió un modelo, agrega
   `--modelo proveedor:modelo[:esfuerzo]` (la lista sale de `python $FOREMAN/core/foreman/modelos.py`).
   Si `proveedor` viene `null`, lee `aviso` y díselo al usuario en vez de elegir otro.
3. **Lánzalo** con el comando de ese proveedor:
   - claude: `claude -p --model <modelo> --effort <esfuerzo> "<encargo>"`
   - codex: `codex exec -m <modelo> -c model_reasoning_effort=<esfuerzo> --sandbox workspace-write "<encargo>"`
     (scouts: `--sandbox read-only`)
   - antigravity: `agy --model <modelo> --sandbox -p "<encargo>"` (en agy el esfuerzo va dentro del nombre del modelo)
4. **El encargo** dice: rol, objetivo, rutas con líneas, archivos que puede editar, el comando que verifica que
   está listo y un tope de turnos. Las reglas de cada rol están en `$FOREMAN/.orquestar/reglas/reglas-<rol>.md`.
5. **Traspaso.** Pide de vuelta un traspaso con la forma de `$FOREMAN/core/plantillas/traspaso.md` y valídalo con
   `python $FOREMAN/core/foreman/traspaso.py validar <archivo>` antes de pasárselo al siguiente.

Roles: **scout** ubica código y devuelve rutas y líneas, sin interpretar. **builder** programa solo los archivos
permitidos y para cuando la verificación pasa. **arquitecto** planifica o destraba; se usa poco.
