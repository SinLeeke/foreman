# Cómo gastar menos cuota programando con agentes de IA en serie, en paralelo y con tres suscripciones (noviembre de 2026)

Lo que más ahorra no es comprimir texto. Lo que más ahorra es reducir el número de vueltas que da el agente, y sobre todo la "cola de verificación" que viene después de la primera edición. Para eso sirven tres cosas: un criterio de parada explícito, límites de turnos calibrados con recordatorios y no romper la caché de prefijos. Además, el trabajo barato debe ir a los modelos que dan más mensajes por ventana (GPT-6 Luna) y el paralelo debe quedar solo para archivos disjuntos.

**TL;DR**
- Medidas con ahorro medido por terceros:
  - **Cortar la cola de verificación con un criterio de parada verificable.** FlowPlan usó 0,32 a 0,76 veces los tokens de Claude Code sin cambiar la tasa de resolución, y prohibir la ejecución de pruebas usó 0,56 a 0,81 veces.
  - **Límites de turnos en el percentil 75, con recordatorios y una extensión dinámica.** En SWE-bench con 3 modelos (Gao y Peng, arXiv 2510.16786), el límite al percentil 75 bajó el costo entre 24 % y 68 %, y la variante dinámica lo bajó otro 12 % a 24 %.
  - **No romper la caché.** Los tokens leídos de caché son el 96 % a 98 % del total.
  - Comprimir la salida (caveman, RTK, Headroom) da entre −19 % y +53 % según la prueba, y a veces rompe tareas.
- En paralelo, los multiagentes cuestan de 1,6 a 7 veces más y no mejoran SWE-bench Verified (−2 % a −15 %). Tu paralelo solo es barato porque reparte cuotas distintas sobre archivos disjuntos. Los traspasos deben ser registros compactos de acción, estado y resultado: en PACT (SUTD, arXiv 2606.05304, SWE-bench Verified con Qwen3-14B), SWE-agent pasó de 2,46 M a 1,30 M tokens por tarea resuelta (−47 %), con una resolución de 25,6 % a 24,2 %. La caché no se comparte entre proveedores, y entre agentes de Claude solo se comparte con los forks.
- Para combinar suscripciones, no uses enrutadores con credenciales de suscripción: Anthropic lo prohíbe desde febrero de 2026, y Google lo considera causa de suspensión. Orquesta las tres CLI oficiales en modo no interactivo y enruta por la cuota que mides. Empaqueta "foreman" como un núcleo de scripts en Python con tres adaptadores finos: plugin de Claude Code, plugin de Codex y plugin de Antigravity (los dos últimos siguen la especificación Agent Plugins). Mide el costo por tarea resuelta con pruebas ocultas y al menos 3 repeticiones: con 8 modelos en SWE-bench Verified, corridas de la misma tarea variaron hasta 30 veces en tokens totales (Bai et al., arXiv 2604.22750).

## 1. Resumen ejecutivo

1. **Criterio de parada explícito y verificación acotada.** Escribir antes de editar qué cambio se espera y cómo se comprobará, y parar cuando se cumple. FlowPlan (York University, noviembre de 2026) midió 0,32 a 0,47 veces los tokens con Haiku 4.5 y 0,72 a 0,76 veces con Sonnet 5, sin cambio significativo en la resolución.\[1\] Ahorro esperado: **25–50 %**.
2. **Límite de turnos calibrado (percentil 75 de tu propio historial), con recordatorios y una extensión única.** "More with Less" (ICSE 2026) midió 24–68 % menos costo con pérdida de resolución menor al 10 %, y la variante dinámica ahorró otro 12–24 %.\[2\]\[3\]\[4\] Ahorro esperado: **20–40 %** sobre tus límites fijos actuales.
3. **No romper la caché.** Fijar modelo, esfuerzo y servidores MCP al inicio, usar /clear entre tareas y /rewind en vez de compactar a mitad de tarea.\[5\] En la API, "Don't Break the Cache" (Lumer et al., PwC, arXiv 2601.06007, enero de 2026; más de 500 sesiones) midió un 79,6 % menos de costo con GPT-5.2, 78,5 % con Claude Sonnet 4.5, 45,9 % con GPT-4o y 41,4 % con Gemini 2.5 Pro, en una tarea de investigación web, no de programación. En suscripción no hay cifra publicada.
4. **Enrutar por cuota.** El trabajo de ubicar y de bajo riesgo va a GPT-6 Luna, que según las estimaciones de OpenAI da unas 20 veces más mensajes por ventana de 5 h que GPT-6.1 Sol en Plus.\[6\]\[7\] No es un ahorro de tokens: multiplica la capacidad disponible.
5. **No usar escritura multiagente ni Agent Teams.** Paralelizar solo entre proveedores distintos y con archivos disjuntos, con mensajes compactos tipo PACT: en SWE-agent, de 2,46 M a 1,30 M tokens por resuelto (−47 %); en OpenHands, −10,3 % con la resolución de 19,40 % a 23,00 %. Evita multiplicar el costo de 1,6 a 7 veces.\[8\]\[9\]
6. Lo que **no** conviene por defecto:
   - Comprimir la salida de herramientas (RTK +44 % y +52,8 % de costo en dos pruebas independientes).\[10\]
   - Grafos de código que el agente no consulta.\[10\]
   - Archivos de contexto extensos: según ETH (Gloaguen et al., arXiv 2602.11988), "no mejoran en general la tasa de éxito y aumentan el costo de inferencia más de un 20 % en promedio".
   - Asesores permanentes cuando el ejecutor ya es fuerte.\[11\]
7. Advertencia transversal: un ahorro medido en un proveedor no se traslada solo. El mismo caveman ahorró 18 % en Claude Code y 3,9 % en Codex.\[12\]
8. Cifras de suscripción: OpenAI publica rangos de mensajes por ventana. Anthropic y Google no publican cuántos tokens cuenta cada ventana ni cómo pesa la caché.\[13\]\[14\] Mide siempre en porcentaje de ventana consumido.
9. Novedad que cambia el reparto: según el Centro de ayuda de OpenAI ("Understanding ChatGPT and Codex usage limits", fines de octubre de 2026), "a partir de diciembre, la asignación de uso de los planes Plus, Pro y Business se compartirá entre ChatGPT y Codex", medida en tokens. Los chats con modelos Instant quedan fuera, así que tu chat con modelos avanzados en el navegador restará cuota a Codex.
10. Orden de implementación recomendado:
    1. medición;
    2. criterio de parada y límites de turnos;
    3. disciplina de caché;
    4. enrutador por cuota;
    5. paralelo.

## 2. Tabla de técnicas

Leyenda de evidencia:
- **[T]** medido por terceros (paper o prueba independiente).
- **[A]** dicho por el autor de la herramienta.
- **[O]** opinión o razonamiento sin medición.

| Técnica | Serie o paralelo | Ahorro medido | Efecto en la calidad | Evidencia (fuente y fecha) | Dificultad | ¿Ya la tengo? |
|---|---|---|---|---|---|---|
| Límite de turnos al percentil 75, con recordatorios de turnos restantes | Serie | 24–68 % de costo | Pérdida menor al 10 %; Gemini 2.5 Pro subió ~3 % con −68 % de costo\[4\] | [T] Gao y Peng, "More with Less", ICSE 2026 (arXiv 2510.16786, octubre de 2025) | Baja | Parcial: tienes 15/30 fijos, sin recordatorios, sin calibrar con tus datos\[3\] |
| Turnos dinámicos: límite bajo más una extensión única si no terminó | Serie | 12–24 % adicional frente al límite fijo | Resolución igual o mejor | [T] mismo paper | Baja | No\[3\] |
| Plan verificable antes de editar y parada al cumplirlo (FlowPlan) | Serie | 0,32–0,76 veces los tokens; ~75 % del ahorro sale de la fase posterior a la primera edición | Sin diferencia significativa (−4,6 a +4,5 puntos)\[1\] | [T] Sepidband et al., FlowPlan, arXiv 2611.13241 (noviembre de 2026), Claude Code 2.1.220, esfuerzo bajo | Baja la regla de parada; alta el servidor de grafos por función | Parcial: plan de 1–3 líneas y "parar al pasar", pero sin cambio esperado verificable |
| No ejecutar pruebas en bucle (una ejecución dirigida al final) | Serie | 0,56–0,81 veces los tokens\[1\] | Sin diferencia significativa en SWE-bench, que tiene pruebas ocultas | [T] "To Run or Not to Run" (ISSTA 2026), reproducido en FlowPlan | Baja | No |
| No romper la caché de prefijos | Serie | 41–80 % de costo en la API (79,6 % GPT-5.2, 78,5 % Sonnet 4.5; tarea de investigación web, no de programación); las lecturas de caché son el 96–98 % de los tokens de Claude Code | Neutro | [T] "Don't Break the Cache", arXiv 2601.06007 (enero de 2026); FlowPlan; documentación de Claude Code (noviembre de 2026) | Baja | Parcial |
| Esfuerzo de razonamiento medio y fijo por rol | Serie | Medio logró el mismo Pass@3 que alto con caveman, ~20 % más barato\[12\] | Neutro en esa prueba | [T] stuckinalocalminima.com (2026), blog independiente | Baja | Sí |
| Archivo de contexto mínimo (solo restricciones y comandos) | Serie | Evita el +20 % de costo que agregan los archivos de contexto\[15\] | Escritos a mano +4 %; generados por modelo −0,5 a −2 %; los resúmenes de repositorio no ayudan\[15\]\[16\]\[17\] | [T] Gloaguen et al., "Evaluating AGENTS.md", ETH, arXiv 2602.11988 (febrero de 2026)\[18\] | Baja | Sí: cerebro.md de 60 líneas con solo lo no deducible |
| Compresión de la prosa de salida (caveman) | Serie | −8,5 % de salida (JetBrains); −13,6 % de costo con intervalo de −30 % a +3,6 % (THOL); +9 % y luego −12 % (Stet); −19 % (Dasein) | JetBrains: 8 mejor, 10 peor, 64 igual\[19\] | [T] catálogo de Bruniaux (30 de septiembre de 2026), que recopila esas pruebas | Baja | No, y está bien |
| Compresión de la salida de herramientas (RTK, Headroom) | Serie | RTK +44 % (Dasein) y +52,8 % (THOL); Headroom +32 % de mediana\[10\]\[19\] | Headroom falló 3 de 18 comprobaciones\[19\] | [T] mismo catálogo | Baja | Probablemente sí, vía Token Optimizer: riesgo |
| Navegación por símbolos (token-savior) | Serie | −43 % de tokens totales en un solo repositorio\[20\] | No medida por el tercero | [T] computingforgeeks (abril de 2026); [A] −80 % de tokens activos en su propio banco de pruebas, no publicado\[20\]\[21\] | Media | No |
| Grafos de repositorio (graphify, code-review-graph, SeeRepo, CodeGraph) | Serie | graphify −3,3 % y code-review-graph −8,5 %, pero el agente nunca llamó la herramienta; SeeRepo 0,96–1,13 veces; CodeGraph −7,6 % con intervalo que cruza cero\[1\]\[10\]\[19\] | Neutro | [T] THOL (julio de 2026); FlowPlan (noviembre de 2026) | Media | Sí (graphify): no demostrado |
| Recorte de la trayectoria con un segundo modelo (AgentDiet) o localización previa (SHERLOC) | Serie | 0,79–1,33 veces: las llamadas extra anulan el ahorro\[1\] | Neutro | [T] FlowPlan (reproducción controlada) | Media | No, y está bien |
| Modelo ejecutor que consulta a uno grande (/advisor, "smart friend") | Serie | Ver el detalle debajo de la tabla | Mejora solo si el ejecutor es más débil que el asesor\[22\] | [A] documentación de Anthropic (noviembre de 2026); [T] allahabadi.dev (2026) | Baja | Parcial: arquitecto ante falla |
| Enrutar por dificultad a modelos de cuota alta | Serie y paralelo | GPT-6 Luna: 350–3000 mensajes cada 5 h, frente a 15–160 de GPT-6.1 Sol\[23\] | Depende de la tarea | [A] estimaciones de OpenAI, página de precios consultada el 18 de noviembre de 2026 | Media | Sí |
| Subagentes para aislar lecturas | Serie | Ahorran contexto, no tokens: cada subagente consume de la misma cuota\[24\] | — | [A] mejores prácticas de Claude Code (noviembre de 2026) | Baja | Sí |
| Agent Teams o multiagente para escribir código | Paralelo | ~7 veces los tokens en modo plan; 1,6–6,2 veces a igual rendimiento; 4–220 veces más tokens de entrada | En SWE-bench Verified todas las arquitecturas multiagente empeoran de −2 % a −15 % | [A] documentación de costos de Claude Code; [T] arXiv 2512.08296 (diciembre de 2025) y arXiv 2505.18286 (mayo de 2025) | — | No, y está bien\[8\]\[9\]\[25\]\[26\] |
| Forks (copian la conversación del jefe) | Paralelo | Su primera solicitud reutiliza la caché del padre; los subagentes comunes no\[27\]\[28\] | Hereda todo el contexto: cada turno es caro | [A] documentación de subagentes de Claude Code | Baja | No ("no forks del jefe")\[29\]\[30\] |
| Mensajes compactos de acción, estado y resultado entre agentes (PACT) | Paralelo | −38,7 % de tokens en promedio; SWE-agent −47 % de tokens por resuelto; OpenHands −10 % y mejor resolución\[31\] | Igual o mejor | [T] Huang et al., PACT, arXiv 2606.05304 (junio de 2026)\[31\]\[32\] | Baja | Parcial: tus traspasos ya son estructurados |
| Memoria compartida con admisión aprendida (Learning to Share) | Paralelo | Menor tiempo total en AssistantBench y GAIA; no mide tokens de programación\[33\] | Igual o mejor | [T] Fioresi et al., ICML 2026 (arXiv 2602.05965)\[34\] | Alta: necesita un controlador entrenado por refuerzo\[33\] | Parcial: solo como idea de "admitir poco" |
| Compactar a mitad de tarea | Serie | Reduce el contexto pero puede borrar estado necesario\[35\] | Riesgo medido de perder detalles para continuar | [T] Compact-Bench, arXiv 2610.31710 (octubre de 2026) | — | Sí (/clear a ~40 %) |

**Detalle del modelo que consulta a uno grande (/advisor):**
- Lanzamiento, abril de 2026 [A]: Sonnet 4.6 con asesor dio +2,7 puntos y −11,9 % de costo.\[36\]\[37\]
- Documentación de Anthropic de noviembre de 2026 [A]:
  - La única combinación cuyo ejecutor consultaba a menudo, en programación, ganó +1,7 puntos con ~2,1 veces el costo.\[38\]
  - La definición de la herramienta agrega ~1000 tokens a cada solicitud aunque nunca se consulte.\[38\]
- Prueba independiente [T]:
  - Opus con asesor Opus: +80–94 % de costo.\[11\]
  - Sonnet con asesor Opus en funciones nuevas: 9 % menos que Opus solo.\[11\]

**Notas sobre lo que ya sabías:**
- "Agent Teams gasta de 3 a 7 veces más": la documentación oficial de costos da ~7 veces con compañeros en modo plan y dice que el costo crece linealmente con cada compañero.\[9\]\[39\] Usa 7 como referencia, no 3.
- "Los subagentes ahorran contexto, no tokens": confirmado por las mejores prácticas de Claude Code. Cada subagente envía sus propias solicitudes y cuenta contra la misma cuota.\[24\]
- Tokenomics (Salim et al., Concordia, arXiv 2601.14470): la etapa de revisión iterativa consumió el 59,4 % de los tokens y la entrada el 53,9 %. Pero se midió con ChatDev en 30 tareas, no con Claude Code ni Codex.\[40\]\[41\] FlowPlan lo confirma en Claude Code por otro camino: dos tercios de los tokens se gastan después de la primera edición.\[1\]
- Learning to Share no se puede implementar tal cual porque requiere un controlador entrenado. Solo apoya la idea de admitir poco y selectivamente en la memoria compartida.\[33\]
- PACT es el más aplicable de los dos.
- Prueba de DZone ("2 de 3 arreglos rotos"): no pude verificarla en esta investigación. Trátala como no comprobada. La prueba de computingforgeeks sí está verificada: abril de 2026, repositorio sindresorhus/ky, Claude Code 2.1.116, Sonnet 4.5, base de 284 473 tokens.\[20\] Confirma que no midió si la tarea quedó bien.

## 3. Tabla de herramientas

"Windows" indica lo declarado o lo razonable. Donde dice "no verificado", pruébalo antes de adoptarlo. Los comandos exactos de instalación deben salir del README del repositorio oficial. Los patrones genéricos y documentados de Claude Code son:
- Plugins: `/plugin marketplace add <dueño>/<repo>` y luego `/plugin install <plugin>@<marketplace>`.\[42\]
- Servidores MCP: `claude mcp add`.

| Herramienta | Qué hace | Windows | Ahorro medido por terceros | Dicho por el autor | Riesgo para la calidad | Licencia | Instalación oficial |
|---|---|---|---|---|---|---|---|
| token-savior (Mibayy) | Servidor MCP de navegación por símbolos, memoria y reescritura de comandos\[21\] | No verificado | −43 % de tokens totales, un repositorio (computingforgeeks, abril de 2026)\[20\] | 97,9 % en tsbench con −80 % de tokens activos; fuente del banco de pruebas no publicada\[21\] | No medido; el banco del autor no es reproducible | MIT | github.com/Mibayy/token-savior (README) |
| Caveman (JuliusBrussee) | Skill de prosa telegráfica, más un proxy local que comprime la salida de herramientas\[19\] | No verificado | −8,5 % de salida (JetBrains); −13,6 % de costo con intervalo que cruza cero (THOL); −19 % (Dasein); +9 %/−12 % (Stet); −0,4 % (Codepointer)\[19\] | −33,2 % de tokens de entrada con el proxy\[43\] | Bajo en prosa; el proxy agrega riesgo | Skill MIT; motor y proxy BSL-1.1; telemetría activada por defecto\[19\] | github.com/JuliusBrussee/caveman |
| claude-token-efficient (drona23) | Un CLAUDE.md con reglas de brevedad | Sí: es solo un archivo | −11,6 % de costo con intervalo de −24,2 % a +1,4 % (THOL); −40 % (computingforgeeks)\[10\]\[20\] | 63 % menos palabras; su propio banco actual da 4–12 %\[19\] | Agrega tokens de entrada en cada turno\[19\] | MIT | Copiar el archivo desde github.com/drona23/claude-token-efficient |
| CodeGraph (colbymchenry) | Grafo local de símbolos y llamadas expuesto por MCP | No verificado | −7,6 % con intervalo que cruza cero (THOL)\[19\] | −44 % de costo en 7 repositorios, una pregunta por repositorio\[19\] | Su README admite ~80 % más contexto residente en sesiones largas\[19\] | MIT | github.com/colbymchenry/codegraph |
| graphify (el que usas) | Grafo del código | No verificado | −3,3 % (THOL), pero el agente nunca llamó la herramienta: no es efecto de la herramienta\[10\] | — | Nulo si no se usa; costo de mantener el grafo | No verificada | Repositorio oficial |
| code-review-graph | Grafo para revisión | No verificado | −8,5 % (THOL), con la misma advertencia\[10\] | — | — | No verificada | Repositorio oficial |
| RTK (Rust Token Killer) | Proxy de CLI que filtra la salida de comandos | No verificado | +44 % de costo (Dasein); +52,8 % (THOL); −4 % y luego +32 % (Marmelab); −2,8 % en reproducción (Codepointer)\[10\] | 48–81 % de la salida de CLI (cifra del mantenedor del catálogo, que declara vínculo con el proyecto)\[19\] | Alto en costo total | No verificada | rtk-ai.app |
| Headroom | Compresión de contexto por proxy | No verificado | +32 % de costo de mediana; falló 3 de 18 comprobaciones\[19\] | — | Alto | No verificada | Repositorio oficial |
| token-optimizer-mcp (ooples) | Caché y compresión por MCP, y ritmo de cuota | Declara soporte para Claude Code, Codex, Copilot y Gemini | Su propio issue #357 informa 1,633 veces el costo de Claude Code solo, con corrección de 0,994 a 0,956 en THOL; −23 % (computingforgeeks)\[44\]\[45\] | 0,71 veces el costo en SWE-bench Verified (7 tareas)\[46\] | Medio a alto con la configuración por defecto | MIT | github.com/ooples/token-optimizer-mcp |
| Tokenade (pi-infected) | Optimizador local de tokens | Declara Claude Code, Codex, Cursor y Copilot | Ninguno independiente: THOL lo mantiene el mismo autor (conflicto de interés)\[47\] | −39 % en sesiones largas (más de 200 mil tokens)\[47\] | No medido por terceros | No verificada | github.com/pi-infected/tokenade |
| claude-mem (thedotmack) | Memoria entre sesiones con hooks, SQLite y Chroma\[19\] | No verificado | Ninguno | ~10 veces menos tokens en la recuperación de memoria\[19\] | Genera memoria gastando tokens; ofrece un servicio alojado y su README promociona una criptomoneda\[19\] | Apache-2.0 | github.com/thedotmack/claude-mem |
| Claude Context (Zilliz) | Índice vectorial del código por MCP | Necesita una base vectorial y un proveedor de embeddings\[19\] | Ninguno | ~40 % menos tokens con igual recuperación\[19\] | El código se envía al proveedor de embeddings; conflicto de interés del vendedor\[19\] | MIT | github.com/zilliztech/claude-context |
| Serena | Servidor MCP con LSP para editar y leer por símbolos | No verificado | Ninguno independiente encontrado | Una skill de terceros (token-saviour) le atribuye −66 % en lectura de código, en su propio banco\[48\] | No medido | No verificada | Repositorio oficial de Serena |
| Token Optimizer (alexgreensh, el que usas) | Nota de calidad del contexto y compresión de la salida de herramientas | — | No encontré mediciones de terceros | — | La compresión de la salida de herramientas es la categoría con peores resultados medidos | No verificada | Repositorio oficial |
| FlowPlan (investigación) | Servidor MCP de grafos de control y datos por función, más la skill /flowfix\[1\] | Python; los grafos de C/C++ usan Joern\[1\] | Es el paper mismo: 0,32–0,76 veces\[1\] | — | Sin cambio significativo de resolución\[1\] | Paquete de reproducción público\[1\] | github.com/MelikaSepidband/FlowPlan |
| Funciones nativas de Claude Code | promptCacheTtl, subagentPromptCacheTtl, /autocompact, /rewind, /advisor, statusLine | Sí | Ver la tabla de técnicas | — | — | Propietaria | Configuración en settings.json |
| claude-code-router, OmniRoute, CLIProxyAPI | Enrutadores y proxies entre proveedores | Sí | No hay mediciones de ahorro de tokens; el beneficio es el precio por llamada\[49\] | — | Con credenciales de suscripción: riesgo de suspensión de la cuenta\[50\]\[51\] | Varias | No recomendados con suscripción |
| LiteLLM, OpenRouter | Pasarelas de API | Sí | — | — | — | — | Solo con claves de API: no sirven para tus suscripciones |

Conclusión sobre enrutadores:
- **Anthropic.** Prohibió en febrero de 2026 que terceros enruten solicitudes con credenciales Free, Pro o Max, y bloquea esos tokens fuera de Claude Code y Claude.ai desde abril de 2026.\[49\]\[50\]\[52\]\[53\]
- **Google.** Las condiciones de Antigravity y Gemini CLI consideran infracción el acceso desde software de terceros.\[51\]\[54\]
- **OpenAI.** Recomienda claves de API para el uso programático de Codex y mantiene aparte un programa de "Sign in with ChatGPT".\[51\] Un proxy afirma que OpenAI "aceptó públicamente" otros arneses, pero eso no garantiza la política futura.\[55\]

Para tres suscripciones, la única vía segura es **invocar las tres CLI oficiales**: claude, codex y agy.

## 4. Qué cambiar en tu sistema (ordenado por impacto)

**Lo que falta (mayor impacto):**
1. **Un banco de medición propio.** Sin él no puedes distinguir ahorro de ruido. Con 8 modelos en SWE-bench Verified, "corridas de la misma tarea pueden diferir hasta 30 veces en tokens totales, y usar más tokens no se traduce en más aciertos" (Bai, Brynjolfsson, Pentland, Pei et al., arXiv 2604.22750, abril de 2026). Es la pieza que hay que construir primero.
2. **Un criterio de parada verificable en cada paso del plan.** Además de las 1–3 líneas de plan, cada paso debe declarar:
   - qué archivos y funciones cambian;
   - qué cambio estructural esperas (por ejemplo, "agregar una guarda nula en X");
   - un único comando de verificación dirigido.

   El builder edita, ejecuta ese comando una vez y para. Esta es la versión barata de FlowPlan. El 75 % del ahorro medido allí venía de eliminar relecturas, revisiones de diferencias y pruebas después de la primera edición.\[1\]
3. **Recordatorios de turnos y extensión dinámica.** Al 60 %, 80 % y 100 % del límite, el hook inyecta una línea corta con los turnos restantes. Al llegar al límite sin terminar, el builder recibe una extensión única del 50 % o escala.
4. **Calibrar los límites con tus registros.** Reemplaza 15 y 30 por el percentil 75 de los turnos de tus tareas resueltas, por rol y por proveedor.
5. **Disciplina de caché en el jefe:**
   - Fijar modelo y esfuerzo al inicio.
   - Ninguna skill de foreman debe llevar `model:` en su frontmatter: cada invocación sería un cambio de modelo y relectura completa sin caché.\[5\]
   - No conectar servidores MCP a mitad de sesión.
   - Usar /rewind para abandonar caminos.\[5\]
   - Usar /compact solo entre tareas.
   - Ojo con `opusplan`: cada vez que entras o sales del modo plan cambia de modelo.\[5\]
6. **Formato de traspaso tipo PACT.** Tus campos (hecho, pendiente, decisiones, descartado, dudas) están bien. Falta "evidencia/artefacto": ruta, comando y resultado de la verificación. También hay que prohibir pegar razonamientos o registros completos.\[31\] El traspaso debe ser un registro estructurado, no texto libre aplanado: la compactación que aplana roles permitió inyectar instrucciones falsas en el 87–100 % de los casos en cinco arneses abiertos, y en 0 % en los que mantienen roles tipados (arXiv 2610.29869, octubre de 2026).\[56\]
7. **Prepararse para la cuota unificada de ChatGPT y Codex.** El Centro de ayuda de OpenAI ("Understanding ChatGPT and Codex usage limits", fines de octubre de 2026) confirma que desde diciembre la asignación de Plus, Pro y Business se compartirá entre ChatGPT y Codex, medida en tokens; los chats con modelos Instant quedan fuera. Tu enrutador debe leer la cuota de Codex en cada decisión y no asumir que solo Codex la consume.

**Lo que está mal o es dudoso:**
1. **Compresión de la salida de herramientas (Token Optimizer).** La categoría tiene los peores resultados independientes: RTK +44 % y +52,8 %, Headroom +32 %.\[10\]\[19\] Desactiva la compresión de salida y compara con el banco de medición. Conserva la nota de calidad si te resulta útil.
2. **graphify.** En THOL el agente ni siquiera llamó a graphify, y un grafo de repositorio (SeeRepo) costó 0,96–1,13 veces en FlowPlan.\[1\]\[10\] Mantenlo solo como recurso opcional de los scouts y mide si lo consultan. Si en 10 tareas no reduce el costo, quítalo.
3. **"Mismo prefijo y lanzamiento escalonado para compartir caché".** La caché no cruza proveedores ni modelos, y un subagente común "no puede leer la caché del padre porque los prefijos difieren".\[5\]\[27\] Solo los forks reutilizan la caché del padre.\[5\]\[28\]\[29\]\[30\] Dos subagentes idénticos del mismo modelo podrían compartir el prefijo de instrucciones y herramientas si son idénticos byte a byte [O], pero es un ahorro pequeño. No diseñes nada que dependa de eso, y comprueba `cache_read_input_tokens` en los registros.
4. **"/clear cuando el contexto pasa de ~40 %".** Con ventanas de 1 millón de tokens, 40 % son unos 400 mil tokens reenviados en cada turno. Usa un umbral absoluto: /clear entre tareas siempre, y `/autocompact` con un valor en tokens (por ejemplo 200k [O], a calibrar). Compactar a mitad de tarea puede perder estado (Compact-Bench),\[35\] así que es preferible cerrar el paso con un traspaso y empezar limpio.
5. **Caché de 1 h en el arquitecto.** La escritura con TTL de 1 h se cobra a una tarifa mayor que la de 5 min. En suscripción, los subagentes usan 5 minutos por defecto,\[5\] y una prueba de terceros sitúa el punto de equilibrio de la hora en 2 aciertos.\[5\]\[57\]\[58\] Un arquitecto que entra solo ante fallas rara vez se consulta 2 veces en la misma hora. Quita el TTL de 1 h salvo en sesiones de depuración intensas.
6. **/advisor como arquitecto permanente.** No lo actives siempre. Cuesta ~1000 tokens por solicitud aunque no se use, y su lectura del historial nunca se cachea.\[38\]\[59\] Solo conviene con Sonnet como ejecutor y consultas escasas.\[11\] Tu arquitecto a pedido es mejor diseño.

**Lo que sobra o se puede simplificar:**
1. Revisiones automáticas: ya las evitas, y Tokenomics y FlowPlan lo respaldan. Mantén las revisiones solo en hitos.
2. Canal de mensajes por archivo entre builders: déjalo, pero con el esquema PACT y un tope de tamaño por mensaje (por ejemplo 15 líneas [O]). Los mensajes libres son la principal fuente de "impuesto de comunicación".\[31\]
3. Reglas de brevedad de salida (estilo caveman): no las agregues. La prosa generada es ~0,05–0,3 % de los tokens de una sesión de Claude Code, y el efecto de caveman sobre el total quedó en ±0,2 % en 662 sesiones (dato del propio proyecto).\[12\]\[43\]

**Lo que está bien y se mantiene:**
- Un solo escritor del plan y del cerebro.
- Archivos asignados una vez por el jefe.
- Olas armadas por script.
- Dos reintentos baratos antes de escalar.
- No hacer forks del jefe para construir: un fork hereda el modelo del padre (Opus) y todo su contexto.\[60\]\[61\]
- Esfuerzo no máximo.
- Instalar solo desde repositorios oficiales.

## 5. Especificación para Claude Code: plugin "foreman"

### 5.1 Hechos de plataforma verificados (noviembre de 2026)

**Claude Code:**
- Manifiesto en `.claude-plugin/plugin.json`. Todo lo demás va en la raíz del plugin: `skills/<nombre>/SKILL.md`, `agents/*.md`, `hooks/hooks.json`, `.mcp.json` y `.lsp.json`.\[62\]
- El catálogo va en `.claude-plugin/marketplace.json`. Se valida con `claude plugin validate <ruta>`.\[63\]
- Campo `engines`, por ejemplo `{"claude-code": ">=2.1.400"}`.\[63\]
- Los hooks basados en archivo deben ir en `hooks/hooks.json` o en `plugin.json`, no en la entrada del catálogo.\[63\]
- Habilitar un plugin con skills, agentes y hooks no invalida la caché. Uno con servidores MCP sí puede invalidarla, salvo que la búsqueda de herramientas las difiera, que es lo predeterminado en los modelos compatibles.\[5\]
- TTL de caché en suscripción: 1 h para la conversación principal y 5 min para todo lo demás (subagentes, flujos, compañeros, forks, compactación). Se ajusta con `promptCacheTtl` y `subagentPromptCacheTtl` (v2.1.242 o posterior) o con `experimental.cacheTtl` en el frontmatter de cada subagente (v2.1.248 o posterior). Un 1 h se ignora mientras se consumen créditos de uso.\[5\]\[27\]\[29\]\[58\]
- Cambiar el esfuerzo conserva la caché en Opus 5.5, Sonnet 5.5, Haiku 5.5 y Fable 5.1 con suscripción. En otros modelos la invalida.\[5\]

**Codex CLI:**
- Lee `AGENTS.md` de forma jerárquica, limitado por `project_doc_max_bytes`.\[64\]\[65\]
- Perfiles como archivos `$CODEX_HOME/<perfil>.config.toml`, seleccionados con `--profile`.\[66\]\[67\]
- Hooks en `.codex/hooks.json`. Requieren `[features] codex_hooks = true` y aprobación con `/hooks`. Hay catorce eventos desde la v0.164.0, entre ellos SessionStart, PreToolUse, PermissionRequest y PostToolUse.\[65\]\[68\]
- Skills en `.agents/skills/` y agentes propios en TOML en `.codex/agents/`.\[64\]\[68\]
- Plugins en paquetes `.codex-plugin/`, gestionados con `codex plugin` y `codex plugin marketplace`.\[67\]\[69\]
- Worktrees gestionados por defecto desde la v0.156.0.\[68\]

**Antigravity CLI (`agy`):**
- Desde el 18 de junio de 2026 reemplaza a Gemini CLI para Google AI Pro.\[70\]
- Conserva Agent Skills, Hooks, Subagentes y Extensiones como plugins, que agrupan skills, reglas, hooks, servidores MCP y agentes propios.\[70\]\[71\]
- Según Google, su catálogo instala cualquier plugin que siga la especificación Agent Plugins, el mismo formato abierto que cargan Codex y Cursor.\[71\]
- La cuota se consulta con `/usage` o `/quota`. Tiene barras separadas para los modelos Gemini y para los de Claude y GPT, y el uso de créditos adicionales está desactivado por defecto.\[13\]\[71\]

**Nombres de modelos sin verificar:** no pude verificar "Gemini 4 Argon" en fuentes. Las fuentes de noviembre de 2026 mencionan Gemini 4 Neon y Carbon y Gemini 3.8 Flash.\[54\]\[72\] Usa el nombre que muestre `/model` en `agy`.

### 5.2 Estructura de carpetas

```
foreman/                                  repositorio y catálogo a la vez
├── .claude-plugin/marketplace.json       catálogo local: un plugin "foreman"
├── core/                                 núcleo neutral (Python 3.11+, sin dependencias)
│   ├── foreman/
│   │   ├── cuota.py        lee la cuota de Claude, Codex y Antigravity y devuelve JSON
│   │   ├── enrutar.py      elige proveedor y modelo por rol, dificultad y cuota
│   │   ├── olas.py         arma olas sin choques desde plan.md (sin modelo)
│   │   ├── lanzar.py       invoca claude -p / codex exec / agy con perfiles fijos
│   │   ├── turnos.py       contador de turnos y extensión dinámica
│   │   ├── traspaso.py     valida y escribe traspasos con esquema fijo
│   │   ├── canal.py        mensajes entre builders (esquema PACT, tope de líneas)
│   │   ├── registro.py     consolida uso de tokens por sesión (Claude JSON y archivos de Codex)
│   │   └── medir.py        banco de pruebas: tareas, brazos, repeticiones, informe
│   ├── esquemas/           traspaso.schema.json, mensaje.schema.json, plan.schema.json
│   └── plantillas/         cerebro.md, plan.md, AGENTS.md mínimo
├── plugins/foreman/                      adaptador de Claude Code
│   ├── .claude-plugin/plugin.json
│   ├── skills/
│   │   ├── foreman-iniciar/SKILL.md      pregunta serie o paralelo, lee la cuota, fija modelo y esfuerzo
│   │   ├── foreman-plan/SKILL.md         plan con archivos por paso, cambio esperado y comando de verificación
│   │   ├── foreman-delegar/SKILL.md      decide entre subagente local y CLI externa vía lanzar.py
│   │   ├── foreman-traspaso/SKILL.md     escribe y lee traspasos
│   │   ├── foreman-hito/SKILL.md         revisión solo a pedido o en un hito
│   │   └── foreman-medir/SKILL.md        corre el banco de medición
│   ├── agents/
│   │   ├── scout.md        model: haiku; solo lectura; responde con rutas y líneas
│   │   ├── builder.md      model: sonnet; edita solo los archivos asignados
│   │   └── arquitecto.md   model: opus; solo se invoca con una falla comprobada
│   ├── hooks/hooks.json
│   ├── scripts/            envoltorios finos que llaman a core/foreman/*.py
│   └── statusline/foreman_status.py
├── adapters/codex/
│   ├── .codex-plugin/      paquete según la especificación Agent Plugins
│   ├── agents/             scout.toml (GPT-6 Luna), builder.toml (GPT-6.1 Terra), arquitecto.toml (Astra)
│   ├── perfiles/           scout.config.toml, builder.config.toml, arquitecto.config.toml
│   └── hooks.json          contador de turnos y bloqueo al límite
├── adapters/antigravity/   plugin según Agent Plugins: mismas skills, reglas y hooks
├── bench/
│   ├── tareas/<id>/        tarea.md, commit_base, pruebas_ocultas/, verificar.ps1
│   └── resultados/
└── tests/                  pruebas unitarias del núcleo (pytest)
```

Decisiones de diseño:
1. **Núcleo en Python, invocado como `python <script>`.** Ya está en tu stack, funciona igual en PowerShell, Git Bash y WSL, y evita depender de bash en Windows. Cada hook se registra con el intérprete explícito, por ejemplo `python "${CLAUDE_PLUGIN_ROOT}/scripts/turnos.py"`. Comprueba en tu versión el nombre exacto de la variable de raíz del plugin.
2. **Skills portables.** Se escriben una sola vez en formato `SKILL.md` y se copian a los tres adaptadores. Los modelos y perfiles no se definen en las skills: los fija el adaptador.
3. **Sin servidores MCP propios en la primera versión.** Sus definiciones ocupan el prefijo de cada llamada y pueden invalidar la caché al conectarse.\[1\]\[5\] Todo se hace con scripts que el agente invoca por la terminal y que devuelven salidas de pocas líneas.

### 5.3 Componentes y qué hace cada uno

**Skills (Claude Code; copias equivalentes en Codex y Antigravity):**

`foreman-iniciar`:
1. Ejecuta `cuota.py` y muestra una tabla de 3 filas.
2. Pregunta si la sesión es en serie o en paralelo (máximo 3).
3. Fija modelo y esfuerzo del jefe para toda la sesión: Opus con esfuerzo medio, nunca máximo.
4. Si la sesión es en paralelo, verifica que el plan tenga archivos disjuntos.

`foreman-plan`. El jefe escribe `plan.md` con el esquema `plan.schema.json`. Cada paso lleva:
- archivos asignados;
- cambio esperado en una línea;
- comando de verificación único;
- dificultad (baja, media o alta);
- proveedor sugerido.

`olas.py` lee ese archivo y arma las olas.

`foreman-delegar`. Llama a `enrutar.py` y decide:
- un subagente local de Claude, si la cuota de Claude está holgada y la tarea es de dificultad media;
- o `lanzar.py` para Codex o Antigravity.

Pasa solo el paso, los archivos asignados y el último traspaso. Nunca pasa el historial del jefe.

`foreman-traspaso`. Usa el esquema fijo de 6 campos (hecho, pendiente, decisiones, descartado, dudas, evidencia) con un tope de 25 líneas. La evidencia es obligatoria: comando de verificación, salida resumida en una línea y diferencia de líneas.

`foreman-hito`. Revisión solo a pedido. Usa un modelo distinto del que escribió el código, si hay cuota, y lee solo la diferencia y el plan.

`foreman-medir`. Ejecuta `medir.py` (ver sección 6).

**Agentes (Claude Code):**

`scout`:
- Herramientas de solo lectura y búsqueda.
- Sale siempre en formato `ruta:línea – motivo`, como máximo 20 líneas.
- Límite inicial de 15 turnos, a recalibrar.

`builder`:
- Edita solo los archivos asignados; un hook lo impide fuera de ellos.
- Ejecuta el comando de verificación una vez al final del paso y como máximo 2 veces más tras corregir.
- Escribe el traspaso.

`arquitecto`:
- Lo invoca el jefe solo tras 2 reintentos fallidos.
- Recibe el traspaso del fallo y los archivos implicados.
- Devuelve un diagnóstico de 10 líneas como máximo; no edita.

Si tu versión admite el campo `maxTurns` en el frontmatter de los subagentes, úsalo. Si no, el hook de turnos cumple la función.

**Hooks y su costo en tokens:**

Un hook de tipo comando no consume tokens del modelo: se ejecuta localmente. Solo cuesta lo que inyecta en el contexto, y ese texto queda en la conversación y se relee (desde la caché) en cada turno posterior. Los hooks que llaman a un modelo (de tipo indicación o agente) sí consumen cuota: no los uses.

| Hook | Evento | Qué hace | Tokens inyectados |
|---|---|---|---|
| Contador de turnos | PostToolUse | Cuenta las llamadas por agente; al 60 %, 80 % y 100 % inyecta "Quedan N turnos: cierra con verificación y traspaso" | ~15 por aviso, 3 avisos por agente |
| Bloqueo al límite | PreToolUse | Pasado el límite y la extensión, deniega herramientas salvo escribir el traspaso | ~20 una vez |
| Guarda de archivos asignados | PreToolUse (Edit y Write) | Deniega editar fuera de los archivos del paso y responde con la lista permitida | 0 si no hay intento; ~30 si bloquea |
| Registro de uso | Stop o SessionEnd | Guarda tokens, caché y duración en `bench/resultados` | 0 |
| Traspaso antes de compactar | PreCompact | Comprueba que exista el traspaso del paso actual; si falta, lo pide | 0 o ~20 |
| Barra de estado | statusLine (en tu settings.json, apuntando al script del plugin) | Muestra la cuota de los 3 proveedores, el contexto en tokens y los turnos | 0: no entra al contexto |

Qué no automatizar con hooks:
- Revisiones.
- Resúmenes generados por modelo.
- Inyección de cerebro.md en cada indicación: ya se carga al inicio como archivo de memoria del proyecto.
- Relectura de reglas en cada turno.

### 5.4 Configuración

`plugin.json`:
- `name: "foreman"`.
- `engines` con la versión mínima de Claude Code que uses.
- `userConfig` para: límites de turnos por rol, umbral de autocompactación en tokens, máximo de builders en paralelo (3) y proveedores habilitados.

`settings.json` del proyecto:
- `statusLine` apuntando al script.
- No tocar `promptCacheTtl`: en suscripción ya es 1 h para la sesión principal.\[5\]
- `subagentPromptCacheTtl` en 5m, que es lo predeterminado.\[5\]

Perfiles de Codex:
- `scout`: GPT-6 Luna, esfuerzo bajo.
- `builder`: GPT-6.1 Terra, esfuerzo medio.
- `arquitecto`: Astra, esfuerzo medio.

Terra da 35–285 mensajes cada 5 h, aproximadamente el doble que Sol.\[23\] Usa Sol o GPT-6.2 Sol solo para pasos de dificultad alta.

Reglas de `enrutar.py`:
1. Dificultad baja: GPT-6 Luna o Gemini Flash.
2. Dificultad media: Sonnet, Terra o Gemini Pro, el que tenga más cuota relativa restante.
3. Dificultad alta: Opus, GPT-6.2 Sol o Astra, solo con falla comprobada o a pedido.
4. Si a un proveedor le queda menos del 15 % de su ventana de 5 h o del 10 % de la semanal [O, calibrable], se excluye.

`cuota.py`:
- Claude: lee la cuota de la barra de estado, como ya haces.
- Codex: lee los archivos de sesión y el último `/status`.
- Antigravity: Google no publica cifras. Lee lo que exponga `agy` con `/usage`;\[13\] si no hay una salida legible por script, usa una entrada manual del porcentaje restante.

### 5.5 Orden de construcción y cómo probar cada pieza

1. **`registro.py` y `medir.py`.**
   - Prueba: correr una tarea trivial con `claude -p --output-format json` y con `codex exec`, y verificar que el informe tenga tokens de entrada, de caché leída y escrita, de salida y de razonamiento.
   - Las pruebas unitarias usan archivos de sesión de ejemplo.
2. **Esquemas y `traspaso.py`.**
   - Prueba con pytest: rechaza traspasos sin evidencia, de más de 25 líneas o con texto libre fuera de los campos.
3. **`turnos.py` y los hooks de turnos y bloqueo.**
   - Prueba: un subagente con límite de 5 turnos debe recibir 3 avisos y quedar bloqueado en el sexto turno.
   - Verificar en `/hooks` (Codex) y en el registro de Claude que el texto inyectado mida lo esperado.
4. **Guarda de archivos asignados.**
   - Prueba: pedir al builder que edite un archivo no asignado y comprobar el bloqueo.
5. **`cuota.py` y la barra de estado.**
   - Prueba: comparar con `/status` de Codex, `/usage` de Antigravity y la barra de Claude en tres momentos distintos.
6. **`enrutar.py`.**
   - Prueba con pytest, con cuotas simuladas: debe excluir al proveedor por debajo del umbral y respetar la dificultad.
7. **`lanzar.py`.**
   - Prueba en PowerShell y en Git Bash: lanzar un scout en cada proveedor con perfil fijo y comprobar que el modelo usado coincide con el perfil.
   - Si `agy` no tiene un modo no interactivo, deja Antigravity como builder manual con traspaso por archivo.
8. **Skills `foreman-iniciar`, `foreman-plan` y `foreman-delegar`.**
   - Prueba: sesión completa en serie con una tarea del banco.
   - Verificar en el registro que no haya cambios de modelo ni de esfuerzo en el jefe y que la caché leída supere el 90 % de los tokens.
9. **`olas.py` y `canal.py`.**
   - Prueba: un plan con dos pasos que tocan el mismo archivo debe quedar en olas distintas.
   - Los mensajes de más de 15 líneas se rechazan.
10. **Adaptadores de Codex y de Antigravity.**
    - Prueba: instalar desde el repositorio local y repetir el paso 8 con cada CLI como builder.
11. **Validación final.**
    - `claude plugin validate .`
    - Instalación con `/plugin marketplace add ./foreman` y `/plugin install foreman@foreman`.\[42\]

## 6. Plan de medición (sobre todo con la cuota de ChatGPT y una calibración chica en Claude)

**Unidad de medida.** El **costo por tarea resuelta** es el costo total de todas las corridas, incluidas las fallidas, dividido por el número de corridas que pasan las pruebas ocultas sin romper las existentes. Registra dos costos:
1. **Porcentaje de la ventana de 5 h consumido**, con `/status` antes y después en Codex, y la barra en Claude. Es la unidad real de una suscripción.
2. **Tokens ponderados por el precio de la API del modelo**, como indicador estable. Ejemplo para GPT-6.1 Sol según la API a octubre de 2026: entrada 2 USD, caché 0,10 USD y salida 10 USD por millón de tokens.\[73\] Es decir, la caché pesa 0,05 y la salida 5 respecto de la entrada. En Claude usa la relación publicada del modelo para lecturas y escrituras de caché a 5 min y a 1 h.

No compares tokens brutos entre Claude y ChatGPT: los tokenizadores y los precios difieren. Compara siempre **ahorros relativos dentro de cada proveedor**.

**Cómo convertir commits reales en tareas al estilo SWE-bench:**
1. Elige commits que corrijan un error o agreguen una función e **incluyan pruebas nuevas o modificadas**. Busca uno de Next.js o React con Vitest o Jest, uno de Python con pytest y, si quieres, uno de Expo con pruebas de lógica, no de interfaz.
2. La base es el commit padre. Las pruebas que el commit agrega y que fallan en la base son las "de fallo a éxito" y quedan **ocultas**: se borran del árbol de la tarea. Las pruebas existentes que pasan son las "de éxito a éxito" y detectan regresiones.
3. El enunciado sale del mensaje del commit o del issue, reescrito sin pistas de la solución.
4. `verificar.ps1` restaura las pruebas ocultas, ejecuta ambos grupos y calcula el tamaño de la diferencia frente a la del commit real ("cambio mínimo": penaliza las diferencias de más del doble de líneas).
5. Cada corrida parte de un worktree limpio en la base. Los worktrees aíslan archivos, no conversaciones, y no hay documentación oficial de que compartan caché.

**Diseño:**
- Tareas: 3, de dificultad media.
- Brazos en Codex:
  - **A**, base: Codex con el perfil builder, sin foreman.
  - **B**, foreman completo.
  - **C**, foreman sin compresión de salida de herramientas y sin graphify (ablación).
- Repeticiones: 3 por brazo y tarea, 27 corridas en total, con GPT-6.1 Terra como builder y esfuerzo medio fijo. Con ~10–30 mensajes por corrida, caben en 1 o 2 ventanas de 5 h de Plus. Repártelas entre días para no tocar el límite semanal.
- Análisis:
  - Mediana y rango por brazo.
  - Comparación pareada por tarea.
  - Resueltas, regresiones y tamaño de la diferencia.
  - Con 3 tareas no hay significancia estadística posible: es una prueba de dirección. Para decisiones firmes, amplía a 10 o más tareas. FlowPlan usó pruebas de permutación pareadas.\[1\]
- Regla de decisión [O]: adoptar un cambio si baja el costo por resuelto un 15 % o más, sin menos tareas resueltas ni más regresiones, en al menos 2 de las 3 tareas.

**Calibración en Claude:**
- Una tarea, brazos A y B, 2 repeticiones cada uno: 4 corridas con Sonnet y esfuerzo medio.
- Comando: `claude -p --output-format json`, que informa entrada, salida, caché leída y caché escrita.
- Comprueba que el **signo** y el **orden de magnitud** del ahorro coincidan con Codex. Si difieren, como el 18 % frente a 3,9 % de caveman, la medición de Codex no se traslada y hay que medir esa técnica en Claude.

**Qué registrar por corrida:**
- Proveedor, modelo, esfuerzo y versión de la CLI.
- Turnos.
- Tokens de entrada, de caché leída y escrita, de salida y de razonamiento.
- Porcentaje de ventana.
- Duración.
- Resultado de las pruebas ocultas y de las existentes.
- Líneas de la diferencia.
- Si se usó la extensión de turnos.
- Si el builder paró por criterio o por límite.

## 7. Evidencia por pregunta y nivel de confianza

1. **Serie.**
   - Evidencia fuerte de terceros (papers con pruebas pareadas):
     - Límites de turnos (ICSE 2026).
     - Criterio de parada y verificación acotada (FlowPlan, noviembre de 2026).
     - No ejecutar en bucle (ISSTA 2026).
     - Caché (enero de 2026).
     - Archivos de contexto mínimos (ETH, febrero de 2026).\[18\]
   - Evidencia débil o contradictoria: compresión de texto y de salida de herramientas, y grafos de repositorio.
   - Herramientas de memoria (claude-mem, Claude Context): solo afirmaciones del autor.\[19\]
2. **Paralelo.**
   - Medido: el multiagente cuesta de 1,6 a 7 veces más y no mejora SWE-bench Verified.\[8\]\[9\]\[26\]
   - Medido: los mensajes compactos (PACT) reducen el costo.\[31\]
   - Sin dato oficial: si los worktrees comparten caché. Solo está documentado que los forks reutilizan la caché del padre.\[28\]\[29\]
   - Sin medición directa: reparto entre proveedores con archivos disjuntos.
3. **Combinar proveedores.**
   - OpenAI publica rangos de mensajes por modelo cada 5 h.\[14\]
   - Anthropic y Google no publican cifras por ventana ni cómo pesa la caché en suscripción.
   - El asesor de Anthropic tiene resultados mixtos según sus propios datos.\[38\]
   - Los enrutadores con credenciales de suscripción están prohibidos o son riesgosos.\[49\]\[51\] LiteLLM y OpenRouter solo sirven con claves de API.
4. **Memoria.**
   - Medido: los archivos de contexto no mejoran en general la tasa de éxito y aumentan el costo de inferencia más de un 20 % en promedio (ETH, arXiv 2602.11988, versión 3 del 29 de septiembre de 2026).
   - Medido: el formato acción-estado-resultado reduce el costo.\[31\]
   - Learning to Share mide tiempo, no tokens, y requiere un controlador entrenado.\[33\]
   - Los servidores MCP de memoria no tienen mediciones independientes encontradas.
5. **Herramientas.** Las únicas pruebas independientes amplias son:
   - THOL (julio de 2026; Claude Code 2.1.206, Sonnet 4.6, 17 tareas y 10 corridas por tarea).\[10\]
   - Dasein (julio de 2026; 100 tareas de SWE-bench Verified, patrocinada por un competidor).\[10\]
   - JetBrains (julio de 2026; 82–86 tareas).
   - computingforgeeks (abril de 2026; un repositorio).\[20\]

   THOL lo mantiene el autor de Tokenade, y Dasein lo opera el fabricante de uno de los brazos: ambos tienen conflicto de interés.\[10\]\[47\]
6. **Medición.** La variabilidad de hasta 30 veces en tokens para la misma tarea (abril de 2026) obliga a repetir y a comparar por pares.\[74\] El caso caveman (−18 % en Claude, −3,9 % en Codex) muestra que la calibración cruzada es necesaria.\[12\]
7. **Plugin.**
   - Formato verificado en la documentación oficial de Claude Code (noviembre de 2026) y en guías de Codex de mayo a agosto de 2026.
   - Antigravity: guías de terceros de noviembre de 2026 que citan a Google.
   - Comprueba en tu instalación: la variable de raíz del plugin en hooks, el modo no interactivo de `agy` y el soporte de `maxTurns` en subagentes.

## Fuentes

1. [FlowPlan: Reducing the Token Cost of Coding Agents with Abstraction-Guided Planning and Verification](https://arxiv.org/pdf/2611.13241)
2. [More with Less: An Empirical Study of Turn-Control Strategies](https://arxiv.org/pdf/2510.16786)
3. [\[2510.16786\] More with Less: An Empirical Study of Turn-Control Strategies for Efficient Coding Agents](https://arxiv.org/abs/2510.16786)
4. [More with Less: An Empirical Study of Turn-Control Strategies for Efficient Coding Agents — Lacuna](https://lacuna.tiptreesystems.com/work/more-with-less-an-empirical-study-of-turn-control-strategies-for-efficient/wrk_f13a9c37ada912ac9d53f526bf5642f2)
5. [How Claude Code uses prompt caching - Claude Code Docs](https://code.claude.com/docs/en/prompt-caching)
6. [Codex usage limits: how they work and how to make them last (2026)](https://www.appmorphy.com/blog/codex-usage-limits)
7. [Codex Usage Limits 2026: 5-Hour, Weekly, Resets · tokenkarma](https://tokenkarma.app/codex-usage-limit/)
8. [Towards a Science of Scaling Agent Systems](https://arxiv.org/html/2512.08296v1)
9. [Manage costs effectively - Claude Code Docs](https://code.claude.com/docs/en/costs)
10. [Context Engineering: Tools & Ecosystem](https://cc.bruniaux.com/guide/context-engineering-tools/)
11. [Claude Code's Advisor Tool, Tested: What It Does and When It Pays Off](https://allahabadi.dev/blogs/ai/claude-code-advisor-tool-tested/)
12. [Caveman Saves Tokens by Doing Less, Not Just Saying Less](https://stuckinalocalminima.com/blog/2026/caveman/)
13. [Google Antigravity Pricing and Usage Limits — Quotum](https://quotum.app/guides/antigravity-usage-limits)
14. [Codex Task Limits: Five-Hour Messages, Cloud Tasks, Credits](https://www.toolcolumn.com/learn/codex-task-limits-explained)
15. [\[2602.11988\] Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?](https://arxiv.org/abs/2602.11988)
16. [Evaluating AGENTS.md](https://academy.dair.ai/papers/evaluating-agents-md)
17. [Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?](https://www.alphaxiv.org/abs/2602.11988v1)
18. [Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?](https://www.sri.inf.ethz.ch/publications/gloaguen2026agentsmd)
19. [Token-saving tools for coding agents: claims and third-party studies | Claude Code Guide](https://cc.bruniaux.com/token-savings/)
20. [Top 20 token-saving tools for coding agents · Balázs Csorba](https://balazscsorba.com/blog/token-saving-tools-coding-agents-top-20)
21. [GitHub - Mibayy/token-savior: MCP server that gets Claude to 97.9% (188/192) on a real coding benchmark at -80% active tokens and -83% wall time, vs 78.3% plain. Structural code navigation + persistent memory engine. Works with every MCP client. · GitHub](https://github.com/mibayy/token-savior)
22. [Guide to the Claude Console for Agents and Claude Code](https://dzeaulfath.medium.com/guide-to-the-claude-console-for-agents-and-claude-code-4ed54208b246)
23. [Codex Usage Limits (Nov 2026): 5-Hour, Weekly, Plus vs Pro](https://leanopstech.com/blog/codex-usage-limits/)
24. [Best practices for Claude Code - Claude Code Docs](https://code.claude.com/docs/en/best-practices)
25. [Single-agent or Multi-agent Systems? Why Not Both?](https://arxiv.org/pdf/2505.18286)
26. [Towards a Science of Scaling Agent Systems](https://arxiv.org/pdf/2512.08296)
27. [Claude Code Prompt Caching: What Breaks It and the TTL Fix](https://skillforge99.com/claude-code-prompt-caching/)
28. [Fix Claude Code's Prompt Caching TTL and Cut API Costs](https://claudcod.com/blog/claude-code-prompt-caching/)
29. [Create custom subagents - Claude Code Docs](https://code.claude.com/docs/en/sub-agents)
30. [Claude Code Subagents and Multi-Agent Orchestration Guide - Delegation, Parallel Fan-Out, and Custom Agent Definitions](https://hidekazu-konishi.com/entry/claude_code_subagents_and_orchestration_guide.html)
31. <https://arxiv.org/pdf/2606.05304>
32. [What Should Agents Say? Action-state Communication for Efficient Multi-Agent Systems](https://arxiv.org/html/2606.05304)
33. [\[2602.05965\] Learning to Share: Selective Memory for Efficient Parallel Agentic Systems](https://arxiv.org/abs/2602.05965)
34. [Learning to Share: Selective Memory for Efficient Parallel Agentic Systems](https://joefioresi718.github.io/LTS_webpage/)
35. [Compact-Bench: Measuring What Context Compaction Costs Long-Horizon Coding Agents](https://arxiv.org/pdf/2610.31710)
36. [The Advisor Tool Is Real, and Anthropic Ranks It Last: The Cost Ladder and the One Number That Decides - Dotzlaw Consulting](https://dotzlaw.com/insights/ai-32-advisor-tool-pattern/)
37. [Claude Code /advisor: The Command That Gives Your Code a Backup Brain](https://www.concretostudio.pt/en/newsroom/anthropic-claude-code-advisor-command)
38. [Optimizing for cost and intelligence - Claude Platform Docs](https://platform.claude.com/docs/en/about-claude/models/optimizing-for-cost-and-intelligence)
39. [Orchestrate teams of Claude Code sessions - Claude Code Docs](https://code.claude.com/docs/en/agent-teams)
40. [\[2601.14470\] Tokenomics: Quantifying Where Tokens Are Used in Agentic Software Engineering](https://arxiv.org/abs/2601.14470)
41. [AI Tokenomics: How to tokenmin while ROImaxxing](https://mmc.vc/research/ai-tokenomics-how-to-tokenmin-while-roimaxxing/)
42. [Install and manage plugins - Claude Code Docs](https://code.claude.com/docs/en/discover-plugins)
43. [Caveman benchmarks and honest numbers - Caveman](https://docs.caveman.so/caveman/benchmarks)
44. [Reduce Claude Code Tokens: 10 Tested Tools](https://computingforgeeks.com/reduce-claude-code-token-usage-tools/)
45. [Benchmark harness and competitive program: rank first on measured session cost · Issue #357 · ooples/token-optimizer-mcp · GitHub](https://github.com/ooples/token-optimizer-mcp/issues/357)
46. [GitHub - ooples/token-optimizer-mcp: 91.5% fewer tokens on tool output on Headroom's own benchmark, where Headroom removes 61.4%. Separately, the same SWE-bench tasks resolved at 0.71x the cost of plain Claude Code. Plus memory across sessions and subscription quota pacing. Claude Code, Codex, Copilot, Gemini and 12 more. Local, MIT. · GitHub](https://github.com/ooples/token-optimizer-mcp)
47. [I open-sourced Tokenade, my token optimizer for coding agents. Here is why the paid model did not hold - DEV Community](https://dev.to/paul_irolla_6b5ae261d0224/i-open-sourced-tokenade-my-token-optimizer-for-coding-agents-here-is-why-the-paid-model-did-not-2ahc)
48. [GitHub - vagkaratzas/token-saviour: Agent skill that routes each coding task to the most token-efficient tool per layer: serena for code reads, rtk for command output, caveman for prose, Ponytail for generated code — −70% tokens measured in a 9-tool benchmark. Installable as a Claude Code plugin or Codex skill. · GitHub](https://github.com/vagkaratzas/token-saviour)
49. [Coding-Agent Routers (2026): claude-code-router vs OmniRoute vs 9router vs CLIProxyAPI vs sub2api — Savings vs. Ban Risk](https://cuihuan.github.io/awesome-ai-gateway/compare/coding-agent-routers-2026.html)
50. [Run GPT-5.6 in Claude Code (Claude Code Router)](https://vallettasoftware.com/blog/post/run-gpt-5-6-in-claude-code)
51. [OmniRoute (2026): Setup, Claude Code, Risks, vs OpenRouter](https://vdf.ai/blog/omniroute/)
52. [How to do OAuth with OpenAI](https://developer.puter.com/tutorials/openai-oauth/)
53. [Governing subscription-authed Claude Code and Codex — Olivares AI](https://olivares.ai/compare/governing-subscription-authed-agents)
54. [Google Antigravity (2026): What It Is, Price, Setup](https://better-design.com/blog/google-antigravity)
55. [claude-code-proxy/README.md at main · raine/claude-code-proxy · GitHub](https://github.com/raine/claude-code-proxy/blob/main/README.md)
56. [Compaction Laundering: Provenance Destruction in Context-Compacting Coding Agents](https://arxiv.org/pdf/2610.29869)
57. [Claude Code Cache TTL: Managing Prompt Lifespans and Costs](https://fast.io/resources/claude-code-cache-ttl/)
58. [Claude Code promptCacheTtl Setting Explained (2026)](https://www.getclaudeskills.com/blog/claude-code-prompt-cache-ttl-settings)
59. [Claude Code Advisor Tool: How to Set Up /advisor](https://claudcod.com/blog/claude-code-advisor-tool/)
60. [Claude Code in Practice: Context, Caching, Subagents, and Skills](https://medium.com/@riyaz.sarah/claude-code-in-practice-context-caching-subagents-and-skills-c565f202e778)
61. [Per-subagent models in Claude Code: cheap fan-out, smart judge](https://backgrind.com/blog/claude-code-subagent-models/)
62. [Plugin manifest reference - Claude Code Docs](https://code.claude.com/docs/en/plugins-reference)
63. [Marketplace reference - Claude Code Docs](https://code.claude.com/docs/en/plugins/marketplace-reference)
64. [Codex CLI Team Configuration: The .codex Directory, Shared Profiles, and Repository-Scoped Settings for Consistent Agent Behaviour](https://codex.danielvaughan.com/2026/05/09/codex-cli-team-configuration-dotcodex-directory-shared-profiles-repository-scoped-settings/)
65. [Codex CLI Cheat Sheet](https://www.agenticcodingweekly.com/p/codex-cli-cheat-sheet)
66. [Codex CLI config.toml Guide 2026 · Majestic Labs](https://majesticlabs.dev/blog/202607/codex-cli-configuration-guide)
67. [Developer commands](https://developers.openai.com/codex/cli/reference)
68. [Codex CLI Guide 2026: Setup, Sandbox, AGENTS.md & MCP](https://blakecrosley.com/guides/codex)
69. [GitHub - RoggeOhta/awesome-codex-cli: Curated list of 150+ tools, skills, subagents & plugins for OpenAI Codex CLI · GitHub](https://github.com/RoggeOhta/awesome-codex-cli)
70. [Gemini CLI Usage Limits (2026): Requests a Day by Plan](https://sessionwatcher.com/guides/gemini-cli-usage-limits)
71. [The complete guide to Google Antigravity - Flavio Copes](https://flaviocopes.com/antigravity/)
72. [What an AI coding agent actually costs per month (and 5 ways to cut it) - DEV Community](https://dev.to/agentcosthub/what-an-ai-coding-agent-actually-costs-per-month-and-5-ways-to-cut-it-14n6)
73. [Codex Usage Limits (Nov 2026): Plus vs Pro, Weekly Limit, Reset](https://standardcompute.com/codex-usage-limits)
74. [\[2604.22750\] How Do AI Agents Spend Your Money? Analyzing and Predicting Token Consumption in Agentic Coding Tasks](https://arxiv.org/abs/2604.22750)
