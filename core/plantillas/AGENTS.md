# foreman: cómo repartir el trabajo (para Codex, Antigravity u otro agente)

foreman está en `FOREMAN=<ruta donde clonaste foreman>`. Reemplaza `$FOREMAN` abajo por esa ruta.

Eres el jefe: planificas y repartes. Antes de delegar cada paso:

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
