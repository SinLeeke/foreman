<p align="center">
  <img src="docs/logo/foreman-logo.png" alt="Logo de foreman: un casco de obra sobre una pila de fichas" width="160">
</p>

<h1 align="center">foreman</h1>

<p align="center">
  El capataz de tus agentes de programación: reparte el trabajo entre Claude Code, Codex y Antigravity
  según el rol de cada tarea y la cuota que le queda a cada suscripción.
</p>

<p align="center">
  <img src="docs/readme/obra.gif" alt="Animación en pixel art: Clawd y dos obreros martillan la misma viga por turnos" width="720">
</p>

> **Proyecto comunitario y no oficial.** No está afiliado ni respaldado por Anthropic, OpenAI ni Google.
> Claude, Claude Code, Codex, ChatGPT, Gemini y Antigravity son marcas de sus dueños; Clawd es la mascota de
> Claude Code, de Anthropic.

## Qué hace

Si pagas varias suscripciones de agentes de IA, cada una tiene su propio límite de uso, y lo normal es gastar una
hasta agotarla mientras las otras sobran. foreman las trata como una cuadrilla:

- **Orquesta.** Un jefe planifica y reparte. Cada paso va a un rol (scout que ubica código, builder que programa,
  arquitecto que decide) y el enrutador elige el proveedor y el modelo para ese rol según la dificultad y la
  cuota que le queda a cada uno.
- **Busca gastar menos cuota.** Lee cuánto le queda a cada suscripción, limita los turnos de cada subagente,
  le impide editar archivos fuera de su paso y pasa el trabajo entre agentes con un traspaso corto en vez de
  repetir todo el contexto.

**Estado:** en construcción, pieza por pieza. **Todavía no hemos medido si foreman ahorra tokens o cuota** frente a
usar un solo agente. El banco de pruebas (`bench/`) existe justamente para medirlo, y cuando haya resultados
publicables se agregarán aquí con su método.

## Qué hay en el repo

| Pieza | Qué hace |
|---|---|
| `core/foreman/cuota.py` | Lee el porcentaje de cuota que queda en la ventana de 5 h y en la semanal de Claude, Codex y Antigravity. |
| `core/foreman/enrutar.py` | Elige proveedor y modelo para un rol según la dificultad y la cuota; descarta a quien tenga poca cuota o no tenga la CLI. Respeta el modelo que elijas a mano. |
| `core/foreman/modelos.py` | Lista los modelos que ofrece cada CLI (Claude, Codex y Antigravity) y valida una elección manual. |
| `core/foreman/turnos.py` | Hook de Claude Code: cuenta los turnos de cada subagente, avisa al 60/80/100 % y corta al pasarse. |
| `core/foreman/guarda.py` | Hook de Claude Code: un subagente solo edita los archivos asignados a su paso. |
| `core/foreman/traspaso.py` | Valida los traspasos entre agentes contra `core/esquemas/traspaso.schema.json`. |
| `core/foreman/registro.py`, `medir.py` | Normalizan el uso de tokens de una corrida y miden el costo por tarea resuelta. |
| `core/foreman/barra.py` | Barra de estado para Claude Code con la cuota y los turnos. |
| `plugins/foreman/` | Plugin de Claude Code: agentes `scout` y `builder` y los hooks de turnos y guarda. |
| `bench/` | Banco de pruebas con tareas reales y pruebas ocultas para comparar modelos y medir costo. |
| `.orquestar/reglas/` | Reglas que reciben scouts, builders y arquitectos, iguales para los tres proveedores. |

El núcleo es Python sin dependencias externas.

## Probarlo

Necesitas Python 3.11 o más y las CLI que uses: `claude`, `codex` y/o `agy`.

```bash
python -m unittest discover -s tests            # pruebas del núcleo
python core/foreman/cuota.py --tabla            # cuánta cuota le queda a cada suscripción
python core/foreman/enrutar.py builder --dificultad media   # a quién le tocaría un builder de dificultad media
claude --plugin-dir plugins/foreman             # Claude Code con el plugin cargado
```

El plugin llama a los scripts de `core/` con rutas relativas, así que úsalo desde una copia completa del repo.

## Elegir el modelo a mano

El enrutador elige solo, pero puedes fijar qué modelo planea, programa o hace scout, con cualquier modelo que
ofrezcan tus CLI:

```bash
python core/foreman/modelos.py                                  # lo que ofrece cada CLI ahora mismo
python core/foreman/enrutar.py arquitecto --modelo codex:gpt-6.2-astra:high
python core/foreman/enrutar.py scout --modelo antigravity:gemini-4-hydrogen-low
```

El formato es `proveedor:modelo[:esfuerzo]`. En Antigravity el esfuerzo va dentro del nombre del modelo
(`gemini-4-neon-medium`); en Claude y Codex va aparte. Para dejarlo fijo, usa las opciones `modelo_scout`,
`modelo_builder` y `modelo_arquitecto` del plugin. Si el modelo no existe en esa CLI, el enrutador lo dice y no elige
otro por su cuenta; si a ese proveedor le queda poca cuota, lo usa igual y avisa.

## Créditos

- [ponytail](https://github.com/DietrichGebert/ponytail): el modo de cambio mínimo con que se programó.
- [andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills): base de las reglas del builder.
- [graphify](https://graphify.com): el mapa del repo que usan los scouts.
- [logo-design-skill](https://github.com/kaankiziltug/logo-design-skill) (MIT): proceso y herramientas con que se diseñó el logo.
- [pixelfx](https://github.com/patch-gg/pixelfx) (MIT): la animación de la obra se hizo con su motor de efectos;
  el código está en `docs/readme/fuente/obra-foreman.js`.
- [more-itertools](https://github.com/more-itertools/more-itertools) (MIT): las tareas de `bench/tareas/` usan
  su código y sus pruebas.

## Licencia

[MIT](LICENSE).
