# Benchmark de ampliación de durableq

Entrega al participante únicamente una copia de `scaffold/`. Su README define
el contrato y sus pruebas públicas funcionan desde la base. La referencia,
las pruebas ocultas y la rúbrica permanecen en el directorio del evaluador.

Desde la raíz del repositorio:

```text
python bench/complejo_sqlite/calibrate.py
python bench/complejo_sqlite/evaluate.py --work RUTA_DE_LA_COPIA --output RUTA_JSON
```

La calibración reemplaza `calibration.json` de forma atómica. Verifica los
archivos congelados en `manifest.json`, ejecuta base pública, base oculta y
referencia completa, y vuelve a ejecutar los casos ocultos con cada defecto
introducido. Cada mutación debe fallar en su prueba de control.

El evaluador solo toma los archivos de `durableq/` de la copia del participante.
Ejecuta los tests públicos y ocultos congelados en un temporal independiente,
con un límite de 45 segundos para la suite y limpieza del árbol de procesos.
Cada ejecución usa su propio temporal. Si dos ejecuciones escriben el mismo
JSON, queda el último informe completo. Usa rutas de salida distintas para
conservar ambos resultados. El directorio padre de la salida debe existir.

El JSON contiene `ok`, `exit_code` del proceso de pruebas (nulo ante errores
de preparación), `timed_out`, conteos, cada ID de prueba y las trazas de fallos.
Ante interrupción marca la prueba iniciada como `interrupted` y las pendientes
como `not_run`. El comando sale con 0 solo si la evaluación pasa.

El fixture legacy es un archivo SQLite creado mediante la API de la base,
comprimido con zlib y codificado en Base64. Los tests lo abren por la API
pública y detectan cambios de migración desde el estado heredado.

La ejecución local requiere Python 3.12 y candidatos de confianza.
El aislamiento de archivos y procesos sirve para las pruebas y sus límites
de tiempo. Para código hostil hace falta un sandbox del sistema operativo.
La calibración y el evaluador funcionan localmente sin red ni modelos.
