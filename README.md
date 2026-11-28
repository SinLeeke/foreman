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
hasta agotarla mientras las otras sobran. Además, casi siempre se usa el modelo más caro para todo, aunque la tarea
no lo necesite. foreman trata a tus agentes como una cuadrilla de obra: **un jefe planifica y reparte**, y cada
paso va a un rol (scout que ubica código, builder que programa, arquitecto que decide) con el modelo que alcanza
para ese trabajo.

Para no derrochar tokens, cada pieza ataca un gasto concreto:

<table>
  <tr>
    <td width="340" align="center"><img src="docs/readme/cuota.gif" alt="Tres obreros con su barra de cuota: el jefe revisa cada barra, el de 9 % duerme y la tarea vuela al que tiene 82 %" width="320"></td>
    <td><b>Mira la cuota antes de repartir.</b> Lee cuánto le queda a cada suscripción en la ventana de 5 h y en
    la semanal (<code>cuota.py</code>). A quien le queda poca no se le asigna trabajo: la tarea va a quien tiene
    más.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/readme/obra.gif" alt="Clawd y dos obreros martillan la misma viga por turnos" width="320"></td>
    <td><b>Reparte por rol, no "el mejor modelo para todo".</b> El enrutador (<code>enrutar.py</code>) manda lo
    fácil a modelos baratos y deja los caros para lo difícil o para cuando algo falló. Tú puedes fijar el modelo
    de cada rol.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/readme/turnos.gif" alt="Un obrero martilla mientras sube un contador de turnos: aviso al 60 y 80 %, tope al 100 % y escribe su traspaso" width="320"></td>
    <td><b>Turnos contados.</b> Cada subagente tiene un tope de llamadas a herramientas, con avisos al 60, 80 y
    100 %, una sola extensión y después solo puede escribir su traspaso (<code>turnos.py</code>). Una tarea
    trabada no se come la cuota dando vueltas.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/readme/guarda.gif" alt="Un obrero arregla su archivo; cuando va a tocar otro, un candado lo bloquea: NO ES TUYO" width="320"></td>
    <td><b>Cada uno en lo suyo.</b> Un subagente solo puede editar los archivos asignados a su paso
    (<code>guarda.py</code>): nada de "ya que estaba, arreglé esto otro", que después hay que revisar o
    deshacer.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/readme/traspaso.gif" alt="Junto a Clawd hay una pila con todo el contexto, pero al siguiente obrero le pasa una sola hoja" width="320"></td>
    <td><b>Traspasos cortos.</b> Cuando el trabajo pasa de un agente a otro, va en un traspaso breve con un formato
    validado (<code>traspaso.py</code>) en vez de copiar toda la conversación al siguiente.</td>
  </tr>
</table>

## Lo que medimos (y lo que no)

<p align="center"><img src="docs/readme/tests.gif" alt="Medalla: TESTS OK, 50 de 50" width="300"></p>

La apuesta de foreman es que **el modelo más barato que alcanza la calidad gasta mucho menos que el más caro**.
Eso sí lo medimos, con tareas reales y pruebas ocultas que el agente no ve (`bench/`):

<p align="center"><img src="docs/readme/graficos/tokens-durableq.svg" alt="Tokens de salida por modelo en la tarea durableq: Terra medium 5.370, Sol medium 14.614, Sol xhigh 25.442, Hydrogen medium 32.575, Sonnet high 34.486, Neon medium 36.849; todos 50/50" width="760"></p>

En una tarea multiarchivo, los seis modelos pasaron las 50 pruebas ocultas. Dentro de Codex, GPT-6.1 Terra lo
resolvió con 5.370 tokens de salida y GPT-6.2 Sol en esfuerzo xhigh con 25.442: casi cinco veces más para el mismo
resultado de pruebas (en la rúbrica de calidad, Terra sacó 9/10 y Sol 10/10).

<p align="center"><img src="docs/readme/graficos/cuota-numeric-range.svg" alt="Cuota de 5 h de Codex gastada en 3 corridas: Terra medium 4 %, Sol medium 12 %, Sol xhigh 18 %" width="760"></p>

En una tarea media, con tres corridas por modelo, Terra gastó el 4 % de la ventana de 5 h de Codex y Sol xhigh
el 18 %, todas correctas.

**Lo que todavía no sabemos:** estos gráficos comparan modelos, no a foreman contra usar un solo agente. **No
hemos medido aún si foreman, en conjunto, ahorra tokens o cuota.** Son pocas corridas, de pocas tareas, y las
lecturas de cuota son aproximadas. El banco está para medir eso; cuando haya resultados se publicarán aquí con su
método.

## Serie o paralelo

Al empezar a programar se decide el modo. Si no lo dices, el agente jefe te pregunta: **en serie** (un paso detrás
de otro) o **en paralelo** (varios bots a la vez, cada uno con sus propios archivos), y en ese caso **con qué
agentes**: Claude, Codex, Antigravity o que decida él según la cuota. Si no hay a quién preguntar, decide solo:
paralelo cuando hay dos o más pasos que tocan archivos distintos.

En paralelo, `ola.py` le da a cada bot su propia copia del repo (una rama `ola/...`), lo lanza con su modelo y su
lista de archivos, y mide la ola completa. Lo probamos en un proyecto real (voybus, una app React Native): tres bots,
uno por proveedor, aplicando una skill de diseño de interacción a tres pantallas, primero en serie y después en
paralelo, con los mismos modelos.

<p align="center"><img src="docs/readme/graficos/ola-serie.svg" alt="En serie: Profile.tsx con Claude 56,6 s, luego Trip.tsx con Codex 57,1 s, luego Lines.tsx con Antigravity 139,7 s; total 253,5 s y 20.009 tokens" width="760"></p>

<p align="center"><img src="docs/readme/graficos/ola-paralelo.svg" alt="En paralelo: los tres bots a la vez, Profile.tsx 65,7 s, Trip.tsx 67,5 s, Lines.tsx 147,8 s; total 147,8 s y 25.371 tokens" width="760"></p>

En paralelo la ola terminó **1,7 veces más rápido** (148 s contra 254 s), con el mismo resultado: en los dos modos
cada bot cambió solo su pantalla y el proyecto pasó su verificación de tipos. **Los tokens no bajan**: es el mismo
trabajo, y la diferencia entre 25 mil y 20 mil es variación entre corridas. El paralelo ahorra tiempo, no tokens. Es
una sola corrida por modo.

```bash
python core/foreman/ola.py plan.json --modo paralelo --proveedores claude,codex,antigravity
python core/foreman/ola.py plan.json --modo serie                 # la misma ola, para comparar
```

El formato del plan está al inicio de `core/foreman/ola.py`; `bench/olas/voybus-ux.json` es el de la prueba. La
medición queda en `.orquestar/medicion/` y las ramas no se integran solas: las revisas y las integras tú.

## Qué hay en el repo

| Pieza | Qué hace |
|---|---|
| `core/foreman/cuota.py` | Lee el porcentaje de cuota que queda en la ventana de 5 h y en la semanal de Claude, Codex y Antigravity. |
| `core/foreman/enrutar.py` | Elige proveedor y modelo para un rol según la dificultad y la cuota; descarta a quien tenga poca cuota o no tenga la CLI. Respeta el modelo que elijas a mano. |
| `core/foreman/ola.py` | Lanza una ola de pasos en paralelo o en serie, cada bot en su copia del repo, y mide tokens, tiempo y cuota. |
| `core/foreman/modelos.py` | Lista los modelos que ofrece cada CLI (Claude, Codex y Antigravity) y valida una elección manual. |
| `core/foreman/turnos.py` | Hook de Claude Code: cuenta los turnos de cada subagente, avisa al 60/80/100 % y corta al pasarse. |
| `core/foreman/guarda.py` | Hook de Claude Code: un subagente solo edita los archivos asignados a su paso. |
| `core/foreman/traspaso.py` | Valida los traspasos entre agentes contra `core/esquemas/traspaso.schema.json`. |
| `core/foreman/registro.py`, `medir.py` | Normalizan el uso de tokens de una corrida y miden el costo por tarea resuelta. |
| `core/foreman/barra.py` | Barra de estado para Claude Code con la cuota y los turnos. |
| `plugins/foreman/` | Plugin de Claude Code: agentes `scout` y `builder` y los hooks de turnos y guarda. |
| `core/plantillas/AGENTS.md` | Instrucciones para usar foreman desde Codex, Antigravity u otro agente que lea `AGENTS.md`. |
| `bench/` | Banco de pruebas con tareas reales y pruebas ocultas para comparar modelos y medir costo. |
| `.orquestar/reglas/` | Reglas que reciben scouts, builders y arquitectos, iguales para los tres proveedores. |

El núcleo es Python sin dependencias externas.

## Instalación y uso

<p align="center"><img src="docs/readme/instalar.gif" alt="Una grua baja una caja rotulada FOREMAN; la caja se abre y los tres obreros salen a trabajar en sus bloques de codigo" width="480"></p>

Necesitas Python 3.11 o más (el núcleo no tiene dependencias) y al menos una de estas CLI con su suscripción:
`claude` (Claude Code), `codex` (Codex) o `agy` (Antigravity).

```bash
git clone https://github.com/SinLeeke/foreman.git
cd foreman
python -m unittest discover -s tests    # comprueba que todo funciona en tu máquina
python core/foreman/cuota.py --tabla    # cuánta cuota le queda a cada suscripción que tengas
```

### Qué funciona en cada agente

<p align="center"><img src="docs/readme/agentes.gif" alt="La misma hoja AGENTS.MD llega a tres puestos: Claude Code, Codex y Antigravity, y los tres obreros construyen su bloque de codigo" width="480"></p>

| | Claude Code | Codex | Antigravity | Otro agente con terminal |
|---|:-:|:-:|:-:|:-:|
| Mirar la cuota, elegir modelo y repartir por rol | ✅ | ✅ | ✅ | ✅ |
| Elegir a mano el modelo de cada rol | ✅ | ✅ | ✅ | ✅ |
| Validar traspasos | ✅ | ✅ | ✅ | ✅ |
| Turnos contados y guarda de archivos (hooks) | ✅ | ✅ | ✅ | — |

Los hooks no dependen de que el modelo obedezca: la propia CLI bloquea la acción. En **Antigravity** están adaptados y
probados con la CLI real: un builder que intentó editar un archivo no asignado fue bloqueado y su archivo asignado sí
se editó. Ahí no se muestran los avisos de turnos al 60 y 80 % (su `PostToolUse` no admite mensajes), pero el tope sí
bloquea. En **Codex** también están probados con la CLI real: bloqueó la edición fuera de lo asignado (con el motivo
del hook) y dejó editar el archivo asignado. En las tres CLI la guarda cubre las herramientas de edición de archivos;
un comando de terminal que escriba un archivo no pasa por ella.

### Claude Code

Carga el plugin desde tu copia del repo (llama a `core/` con rutas relativas, así que no lo copies a otra parte):

```bash
claude --plugin-dir /ruta/a/foreman/plugins/foreman
```

Trae los agentes `scout` y `builder` y los hooks de turnos y guarda. Sus opciones (turnos por rol, proveedores
habilitados y modelo fijo por rol) están en `plugins/foreman/.claude-plugin/plugin.json`.

### Codex y Antigravity

Los dos leen un archivo `AGENTS.md` en la carpeta de tu proyecto (Antigravity también acepta `GEMINI.md`). foreman
trae uno listo: le enseña al agente a mirar la cuota, preguntarle al enrutador a quién le toca cada paso, lanzarlo
con el comando correcto y validar el traspaso.

1. Copia `core/plantillas/AGENTS.md` a la raíz de tu proyecto. Si ya tienes un `AGENTS.md`, pega su contenido al
   final.
2. Reemplaza `$FOREMAN` por la ruta donde clonaste foreman (por ejemplo `C:/Users/tu-usuario/foreman`).
3. Abre `codex` o `agy` en tu proyecto y pídele la tarea normalmente, por ejemplo: *"reparte esta tarea con
   foreman: agrega validación al formulario de registro"*.

Para que además tengan turnos contados y guarda de archivos, instala los hooks siguiendo
`plugins/foreman/codex/README.md` o `plugins/foreman/antigravity/README.md`. Solo se activan en los procesos que
lanza foreman (con la variable `FOREMAN_ROL`), nunca en tu sesión normal.

Lo probamos así con los dos: ante *"¿a quién le tocaría un builder de dificultad media?"*, Codex y Antigravity
ejecutaron el enrutador de foreman y respondieron con su resultado.

### Otro agente

Cualquier agente que lea instrucciones de un archivo y pueda correr comandos sirve: usa el mismo
`core/plantillas/AGENTS.md` con el nombre de archivo que ese agente lea. Si su CLI no es `claude`, `codex` ni `agy`,
el enrutador no lo va a elegir como proveedor, pero el agente igual puede usar foreman para repartir el trabajo
entre los tres.

### Comandos útiles

```bash
python core/foreman/cuota.py --tabla                         # cuota de cada suscripción
python core/foreman/enrutar.py builder --dificultad media    # a quién le toca un builder de dificultad media
python core/foreman/modelos.py                               # modelos que ofrece cada CLI
python core/foreman/traspaso.py validar traspaso.md          # valida un traspaso antes de pasarlo
python core/foreman/ola.py plan.json --modo paralelo           # lanza una ola de bots en paralelo y la mide
```

## Elegir el modelo a mano

<p align="center"><img src="docs/readme/elegir-modelo.gif" alt="Un obrero elige el casco SONNET en un estante con cascos SOL, TERRA, NEON y SONNET, se lo pone y martilla su bloque de codigo" width="480"></p>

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

<p align="center"><img src="docs/readme/creditos.gif" alt="Los tres obreros terminan una pared de bloques de codigo y levantan un cartel GRACIAS" width="480"></p>

- [ponytail](https://github.com/DietrichGebert/ponytail): el modo de cambio mínimo con que se programó.
- [andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills): base de las reglas del builder.
- [graphify](https://graphify.com): el mapa del repo que usan los scouts.
- [logo-design-skill](https://github.com/kaankiziltug/logo-design-skill) (MIT): proceso y herramientas con que se diseñó el logo.
- [pixelfx](https://github.com/patch-gg/pixelfx) (MIT): el motor de las animaciones. Las escenas de la obra son
  propias (`docs/readme/fuente/`) y las hicieron Claude, Codex y Antigravity repartiéndose las escenas; la medalla
  de "TESTS OK" es un efecto de su biblioteca con otro texto.
- [more-itertools](https://github.com/more-itertools/more-itertools) (MIT): las tareas de `bench/tareas/` usan
  su código y sus pruebas.

## Licencia

[MIT](LICENSE).
