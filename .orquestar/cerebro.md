# Cerebro — foreman

## Estado
- Experimento retomado de Claude y completado: nueve corridas de numeric_range (tres por modelo), todas correctas, sin regresiones y robustez 5/5. Con las doce anteriores: 21/21 con calidad completa.
- Informe local: bench/resultados/consenso-modelos-2026-11-27.txt; datos y parches preservados en bench/resultados/.
- Calibración: base ocultas 1/3 y robustez 3/5; referencia dc2664b ocultas 3/3 y robustez 5/5. Suite Foreman: 96 tests OK.

## Decisiones
- 2026-11-27 — Usuario eligió solo terminar el experimento; no crear TRD, APP-FLOW, TESTING-GUIDE ni IMPLEMENTATION-PLAN. No volver a consultar esas guías para este cierre.
- 2026-11-27 — Medianas numeric_range: Terra medium 87.7 s; Sol medium 201.8 s; Sol xhigh 281.3 s. Todos 3/3. No cambiar pesos globales con esta muestra.
- 2026-11-27 — Usuario propone tareas complejas y trabajos sin acceso entre sí. Este bloque queda como calibración localizada; el siguiente requiere varios módulos, proyectos distintos y aislamiento comprobado.

## Convenciones no obvias
- Los resultados y parches locales están ignorados en bench/resultados; no borrar corridas previas.
- Nueve corridas nuevas en modelos-codex-numeric-range-2026-11-27.jsonl; resumen y búsqueda de referencias en resumen-numeric-range-2026-11-27.json.
- Runtime nuevo: Python uv 3.12.15 y Codex 0.172.0. CLI hija requiere limpiar integración runtime heredada de Desktop; alias Python de Windows causó conflictos.
- Valores vacíos GIT_CONFIG_VALUE_* causan errores al restaurar os.environ con patch.dict en Windows; pruebas pasan con configuración preservada en GIT_CONFIG_PARAMETERS o sin esas variables locales.

## Cuidado
- Todo el proyecto estaba sin seguimiento en git al retomar; no restaurar ni limpiar archivos del usuario.
- Aislamiento actual: copias sin historial y sesiones separadas, pero disco compartido sin barrera de lectura demostrada. Búsqueda de referencias en nueve sesiones sin coincidencias; no es garantía de aislamiento.
- Docker no apareció en PATH y WSL informó que no estaba instalado. No se cambió infraestructura.
- Orden fijo A/B/C y cuota compartida/redondeada: evitar inferencias generales de costo; tiempo registrado excluye evaluación externa.
