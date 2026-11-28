"""Graficos del README: mismo resultado, costo distinto segun el modelo. Datos medidos el 27-11-2026.

  python docs/readme/graficos/generar_graficos.py

Fuentes (corridas locales del banco; bench/resultados/ no se versiona):
- durableq: bench/resultados/complejo/bb28.../<brazo>/first/result.json (Codex) y
  bench/resultados/complejo-otros/*/<brazo>-first.jsonl (Antigravity, Claude); rubrica en rubrica-complejo-2026-11-27.json.
- numeric_range: bench/resultados/resumen-numeric-range-2026-11-27.json (cuota_5h_total de 3 corridas por brazo).
"""
from pathlib import Path

FONDO, TEXTO, TENUE, REJILLA = "#0D1117", "#E6EDF3", "#8B949E", "#21262D"
COLOR = {"codex": "#10A37F", "antigravity": "#5B6CF0", "claude": "#D97757"}
NOMBRE = {"codex": "Codex", "antigravity": "Antigravity", "claude": "Claude Code"}

# modelo, proveedor, tokens de salida, rubrica /10 (las 6 pasaron 50/50 pruebas ocultas al primer intento)
DURABLEQ = [
    ("GPT-6.1 Terra · medium", "codex", 5370, 9),
    ("GPT-6.2 Sol · medium", "codex", 14614, 10),
    ("GPT-6.2 Sol · xhigh", "codex", 25442, 10),
    ("Gemini 4 Hydrogen · medium", "antigravity", 32575, 9),
    ("Claude Sonnet 5.5 · high", "claude", 34486, 10),
    ("Gemini 4 Neon · medium", "antigravity", 36849, 9),
]
# modelo, % de la ventana de 5 h de Codex gastado en 3 corridas (las 9 corridas correctas)
NUMERIC = [("GPT-6.1 Terra · medium", "codex", 4), ("GPT-6.2 Sol · medium", "codex", 12), ("GPT-6.2 Sol · xhigh", "codex", 18)]


def barras(titulo, subtitulo, filas, maximo, fmt, nota_fila, pie, archivo, ancho=760):
    izq, der, alto_fila, top = 230, 150, 34, 92
    plot = ancho - izq - der
    alto = top + len(filas) * alto_fila + 64 + 16 * len(pie) + (22 if len({f[1] for f in filas}) > 1 else 0)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" '
         f'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif" role="img" aria-label="{titulo}">',
         f'<rect width="{ancho}" height="{alto}" rx="12" fill="{FONDO}"/>',
         f'<text x="24" y="36" fill="{TEXTO}" font-size="18" font-weight="600">{titulo}</text>',
         f'<text x="24" y="60" fill="{TENUE}" font-size="13">{subtitulo}</text>']
    for k in range(5):  # rejilla recesiva
        x = izq + plot * k / 4
        s.append(f'<line x1="{x:.0f}" y1="{top-10}" x2="{x:.0f}" y2="{top+len(filas)*alto_fila}" stroke="{REJILLA}"/>')
        s.append(f'<text x="{x:.0f}" y="{top+len(filas)*alto_fila+16}" fill="{TENUE}" font-size="11" text-anchor="middle">{fmt(maximo*k/4)}</text>')
    for i, fila in enumerate(filas):
        nombre, prov, valor = fila[:3]
        y = top + i * alto_fila
        w = max(4, plot * valor / maximo)
        s.append(f'<text x="{izq-12}" y="{y+17}" fill="{TEXTO}" font-size="13" text-anchor="end">{nombre}</text>')
        s.append(f'<rect x="{izq}" y="{y+4}" width="{w:.1f}" height="20" rx="4" fill="{COLOR[prov]}"/>')
        s.append(f'<text x="{izq+w+8:.1f}" y="{y+18}" fill="{TEXTO}" font-size="12" font-weight="600">{fmt(valor)}'
                 f'<tspan fill="{TENUE}" font-weight="400">{nota_fila(fila)}</tspan></text>')
    ley_y = top + len(filas) * alto_fila + 40
    provs = list(dict.fromkeys(f[1] for f in filas))
    x = 24
    for prov in provs if len(provs) > 1 else []:  # una sola serie no lleva leyenda: el subtitulo la nombra
        s.append(f'<rect x="{x}" y="{ley_y-9}" width="10" height="10" rx="2" fill="{COLOR[prov]}"/>'
                 f'<text x="{x+16}" y="{ley_y}" fill="{TENUE}" font-size="12">{NOMBRE[prov]}</text>')
        x += 40 + len(NOMBRE[prov]) * 6.5
    y_pie = ley_y + (22 if len(provs) > 1 else 0)
    for j, linea in enumerate(pie):
        s.append(f'<text x="24" y="{y_pie + j*16}" fill="{TENUE}" font-size="11">{linea}</text>')
    s.append('</svg>')
    Path(__file__).with_name(archivo).write_text("\n".join(s), encoding="utf-8")


miles = lambda v: f"{v:,.0f}".replace(",", ".")
barras("Misma tarea, mismo resultado, distinto costo",
       "Tarea multiarchivo (durableq): los 6 pasaron 50/50 pruebas ocultas al primer intento",
       DURABLEQ, 40000, miles, lambda f: f"  · rúbrica {f[3]}/10",
       ["Tokens de salida que informa cada CLI, 1 corrida por modelo, 27-11-2026.",
        "Cada proveedor cuenta tokens a su manera: compara dentro de un mismo color."],
       "tokens-durableq.svg")
barras("Lo que se paga con una suscripción es cuota",
       "Codex, tarea media (numeric_range): % de la ventana de 5 h gastado en 3 corridas, las 9 correctas",
       NUMERIC, 20, lambda v: f"{v:.0f} %", lambda f: "",
       ["Lectura de cuota aproximada y compartida con otros procesos, 27-11-2026."],
       "cuota-numeric-range.svg")
print("ok")
