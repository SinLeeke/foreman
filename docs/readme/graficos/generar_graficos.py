"""Graficos del README: mismo resultado, costo distinto segun el modelo. Datos medidos el 27-11-2026.

  python docs/readme/graficos/generar_graficos.py

Fuentes (corridas locales del banco; bench/resultados/ no se versiona):
- durableq: bench/resultados/complejo/bb28.../<brazo>/first/result.json (Codex) y
  bench/resultados/complejo-otros/*/<brazo>-first.jsonl (Antigravity, Claude); rubrica en rubrica-complejo-2026-11-27.json;
  minutos = duracion de la sesion del agente.
- numeric_range: bench/resultados/resumen-numeric-range-2026-11-27.json (cuota_5h_total de 3 corridas por brazo).
"""
from pathlib import Path

FONDO, PANEL, TEXTO, TENUE, REJILLA, VACIO = "#0D1117", "#161B22", "#E6EDF3", "#8B949E", "#21262D", "#2A3140"
VERDE, ROJO = "#3FB950", "#F85149"
COLOR = {"codex": "#10A37F", "antigravity": "#5B6CF0", "claude": "#D97757"}
CASCO = {"codex": "#6FE0BD", "antigravity": "#A9B4FF", "claude": "#F2C14E"}
NOMBRE = {"codex": "Codex", "antigravity": "Antigravity", "claude": "Claude Code"}
FUENTE = "-apple-system, Segoe UI, Helvetica, Arial, sans-serif"

# modelo, proveedor, tokens de salida, rubrica /10, minutos (las 6 pasaron 50/50 pruebas ocultas al primer intento)
DURABLEQ = [
    ("GPT-6.1 Terra · medium", "codex", 5370, 9, 2.0),
    ("GPT-6.2 Sol · medium", "codex", 14614, 10, 6.0),
    ("GPT-6.2 Sol · xhigh", "codex", 25442, 10, 9.3),
    ("Gemini 4 Hydrogen · medium", "antigravity", 32575, 9, 4.5),
    ("Claude Sonnet 5.5 · high", "claude", 34486, 10, 4.4),
    ("Gemini 4 Neon · medium", "antigravity", 36849, 9, 6.8),
]
# modelo, % de la ventana de 5 h de Codex gastado en 3 corridas (las 9 corridas correctas)
NUMERIC = [("GPT-6.1 Terra · medium", 4), ("GPT-6.2 Sol · medium", 12), ("GPT-6.2 Sol · xhigh", 18)]

miles = lambda v: f"{v:,.0f}".replace(",", ".")
coma = lambda v: f"{v:.1f}".replace(".", ",")


def casco(x, y, prov):
    """Iconito de casco en pixeles (12x8) del color del proveedor."""
    c, d = CASCO[prov], COLOR[prov]
    return (f'<g shape-rendering="crispEdges"><rect x="{x+3}" y="{y}" width="6" height="2" fill="{c}"/>'
            f'<rect x="{x+1}" y="{y+2}" width="10" height="4" fill="{c}"/><rect x="{x+5}" y="{y}" width="2" height="6" fill="#FFFFFF" opacity=".6"/>'
            f'<rect x="{x}" y="{y+6}" width="12" height="2" fill="{d}"/></g>')


def segmentos(x, y, w_total, frac, color, alto=14, celdas=40):
    """Barra en celdas, como las barras de cuota de las animaciones."""
    paso = w_total / celdas
    llenas = round(frac * celdas)
    return "".join(f'<rect x="{x + i*paso:.1f}" y="{y}" width="{paso-1.5:.1f}" height="{alto}" rx="1" '
                   f'fill="{color if i < llenas else VACIO}"/>' for i in range(celdas))


def cabecera(ancho, alto, titulo, subtitulo):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" '
            f'font-family="{FUENTE}" role="img" aria-label="{titulo}">',
            f'<rect width="{ancho}" height="{alto}" rx="14" fill="{FONDO}"/>',
            f'<rect x="1" y="1" width="{ancho-2}" height="{alto-2}" rx="13" fill="none" stroke="{REJILLA}"/>',
            f'<rect x="0" y="0" width="{ancho}" height="6" rx="3" fill="#F5B800"/>'
            + "".join(f'<path d="M{x} 0 l6 0 l-6 6 l-6 0 Z" fill="#1B1B1F"/>' for x in range(6, ancho, 16)),
            f'<text x="28" y="42" fill="{TEXTO}" font-size="20" font-weight="700">{titulo}</text>',
            f'<text x="28" y="66" fill="{TENUE}" font-size="13">{subtitulo}</text>']


def grafico_tokens():
    ancho, top, fila = 960, 112, 40
    alto = top + len(DURABLEQ) * fila + 92
    x_nom, x_bar, w_bar = 52, 262, 330
    x_val, x_pru, x_rub, x_min = 600, 742, 816, 936
    s = cabecera(ancho, alto, "Misma tarea, mismo resultado, distinto costo",
                 "Tarea multiarchivo (durableq). Los 6 modelos pasaron las 50 pruebas ocultas al primer intento.")
    for x, t in ((x_bar, "tokens de salida"), (x_pru, "pruebas"), (x_rub, "rúbrica"), (x_min, "min")):
        anchor = "end" if t == "min" else "start"
        s.append(f'<text x="{x}" y="{top-14}" fill="{TENUE}" font-size="11" text-anchor="{anchor}" letter-spacing=".5">{t.upper()}</text>')
    maximo = 40000
    for i, (nombre, prov, tok, rub, minutos) in enumerate(DURABLEQ):
        y = top + i * fila
        if i % 2 == 0:
            s.append(f'<rect x="16" y="{y-6}" width="{ancho-32}" height="{fila-4}" rx="8" fill="{PANEL}"/>')
        s.append(casco(28, y + 6, prov))
        s.append(f'<text x="{x_nom}" y="{y+17}" fill="{TEXTO}" font-size="13.5">{nombre}</text>')
        s.append(segmentos(x_bar, y + 5, w_bar, tok / maximo, COLOR[prov]))
        s.append(f'<text x="{x_val}" y="{y+17}" fill="{TEXTO}" font-size="13.5" font-weight="700">{miles(tok)}</text>')
        s.append(f'<rect x="{x_pru}" y="{y+3}" width="52" height="18" rx="9" fill="{VERDE}" opacity=".15"/>'
                 f'<text x="{x_pru+26}" y="{y+16}" fill="{VERDE}" font-size="12" font-weight="700" text-anchor="middle">50/50</text>')
        s.append("".join(f'<rect x="{x_rub + k*7}" y="{y+6}" width="5" height="12" rx="1" fill="{TEXTO if k < rub else VACIO}"/>'
                         for k in range(10)) + f'<text x="{x_rub+74}" y="{y+17}" fill="{TENUE}" font-size="12">{rub}</text>')
        s.append(f'<text x="{x_min}" y="{y+17}" fill="{TENUE}" font-size="13" text-anchor="end">{coma(minutos)}</text>')
    # marca x4,7 junto al valor de Sol xhigh, comparado con Terra (ambos Codex)
    y = top + 2 * fila
    s.append(f'<rect x="{x_val+64}" y="{y+2}" width="80" height="20" rx="10" fill="#F5B800"/>'
             f'<text x="{x_val+104}" y="{y+16}" fill="#1B1B1F" font-size="12" font-weight="800" text-anchor="middle">×4,7 Terra</text>')
    ley = top + len(DURABLEQ) * fila + 22
    x = 28
    for prov in ("codex", "antigravity", "claude"):
        s.append(casco(x, ley - 8, prov) + f'<text x="{x+18}" y="{ley}" fill="{TENUE}" font-size="12">{NOMBRE[prov]}</text>')
        x += 40 + len(NOMBRE[prov]) * 7
    for j, linea in enumerate(("Tokens de salida que informa cada CLI, 1 corrida por modelo, 27-11-2026. Rúbrica ciega /10, mediana de tres jueces.",
                               "Cada proveedor cuenta tokens a su manera: compara dentro de un mismo color. ×4,7 = Sol xhigh / Terra medium, ambos Codex.")):
        s.append(f'<text x="28" y="{ley+26+j*17}" fill="{TENUE}" font-size="11.5">{linea}</text>')
    s.append("</svg>")
    return "\n".join(s)


def grafico_cuota():
    ancho, top, fila = 900, 112, 52
    alto = top + len(NUMERIC) * fila + 58
    x_nom, x_bat, celdas, paso = 52, 262, 20, 22
    s = cabecera(ancho, alto, "Lo que se paga con una suscripción es cuota",
                 "Codex, tarea media (numeric_range): ventana de 5 h gastada en 3 corridas. Las 9 corridas, correctas.")
    s.append(f'<text x="{x_bat}" y="{top-14}" fill="{TENUE}" font-size="11" letter-spacing=".5">CADA CELDA = 1 % DE LA VENTANA DE 5 H</text>')
    for i, (nombre, pct) in enumerate(NUMERIC):
        y = top + i * fila
        if i % 2 == 0:
            s.append(f'<rect x="16" y="{y-8}" width="{ancho-32}" height="{fila-6}" rx="8" fill="{PANEL}"/>')
        s.append(casco(28, y + 9, "codex"))
        s.append(f'<text x="{x_nom}" y="{y+20}" fill="{TEXTO}" font-size="13.5">{nombre}</text>')
        w = celdas * paso
        s.append(f'<rect x="{x_bat-4}" y="{y-2}" width="{w+6}" height="30" rx="5" fill="none" stroke="#4C5466" stroke-width="2"/>'
                 f'<rect x="{x_bat+w+3}" y="{y+8}" width="5" height="10" rx="1" fill="#4C5466"/>')
        for k in range(celdas):
            c = COLOR["codex"] if k < pct else VACIO  # un solo tono: la cantidad la da el numero de celdas
            s.append(f'<rect x="{x_bat + k*paso}" y="{y+2}" width="{paso-4}" height="22" rx="2" fill="{c}"/>')
        s.append(f'<text x="{x_bat+w+24}" y="{y+20}" fill="{TEXTO}" font-size="16" font-weight="800">{pct} %</text>')
    y = top + 2 * fila
    s.append(f'<rect x="{x_bat+w+82}" y="{y+3}" width="78" height="22" rx="11" fill="#F5B800"/>'
             f'<text x="{x_bat+w+121}" y="{y+18}" fill="#1B1B1F" font-size="12.5" font-weight="800" text-anchor="middle">×4,5 Terra</text>')
    s.append(f'<text x="28" y="{top + len(NUMERIC)*fila + 24}" fill="{TENUE}" font-size="11.5">Lectura de cuota aproximada y compartida '
             f'con otros procesos, 27-11-2026. ×4,5 = 18 % / 4 %.</text>')
    s.append("</svg>")
    return "\n".join(s)


# Ola real en voybus (28-11-2026): la skill ux-interaccion aplicada a tres pantallas, un bot por proveedor.
# Fuente: <voybus>/.orquestar/medicion/ola-20261128-003244.json (paralelo) y ola-20261128-003525.json (serie).
# paso, pantalla, proveedor, modelo, inicio s, duracion s, tokens de salida. Las 6 corridas: solo su archivo, typecheck OK.
OLA = {
    "paralelo": {"pared": 147.8, "pasos": [("perfil", "Profile.tsx", "claude", "Sonnet · medium", 0, 65.7, 8342),
                                           ("viaje", "Trip.tsx", "codex", "Terra · medium", 0, 67.5, 1392),
                                           ("lineas", "Lines.tsx", "antigravity", "Hydrogen · medium", 0, 147.8, 15637)]},
    "serie": {"pared": 253.5, "pasos": [("perfil", "Profile.tsx", "claude", "Sonnet · medium", 0, 56.6, 7114),
                                        ("viaje", "Trip.tsx", "codex", "Terra · medium", 56.6, 57.1, 1618),
                                        ("lineas", "Lines.tsx", "antigravity", "Hydrogen · medium", 113.7, 139.7, 11277)]},
}


def grafico_ola(modo):
    """Linea de tiempo de una ola: misma escala (0 a 260 s) en serie y en paralelo para compararlas a simple vista."""
    d = OLA[modo]
    ancho, top, fila, maximo = 960, 112, 46, 260
    x_nom, x0, w = 52, 292, 480
    alto = top + len(d["pasos"]) * fila + 96
    tokens = sum(p[6] for p in d["pasos"])
    titulo = "En paralelo: los tres bots a la vez" if modo == "paralelo" else "En serie: un bot detrás de otro"
    s = cabecera(ancho, alto, titulo, "Voybus: la skill ux-interaccion aplicada a tres pantallas, un bot por proveedor. "
                 "Las 3 terminaron y pasan el typecheck.")
    for k in range(0, maximo + 1, 60):
        x = x0 + w * k / maximo
        s.append(f'<line x1="{x:.0f}" y1="{top-8}" x2="{x:.0f}" y2="{top+len(d["pasos"])*fila}" stroke="{REJILLA}"/>'
                 f'<text x="{x:.0f}" y="{top+len(d["pasos"])*fila+16}" fill="{TENUE}" font-size="11" text-anchor="middle">{k} s</text>')
    for i, (pid, pantalla, prov, modelo, ini, dur, tok) in enumerate(d["pasos"]):
        y = top + i * fila
        if i % 2 == 0:
            s.append(f'<rect x="16" y="{y-6}" width="{ancho-32}" height="{fila-6}" rx="8" fill="{PANEL}"/>')
        s.append(casco(28, y + 6, prov))
        s.append(f'<text x="{x_nom}" y="{y+12}" fill="{TEXTO}" font-size="13.5">{pantalla}</text>'
                 f'<text x="{x_nom}" y="{y+29}" fill="{TENUE}" font-size="11.5">{NOMBRE[prov]} · {modelo}</text>')
        xa, wb = x0 + w * ini / maximo, max(6, w * dur / maximo)
        s.append(segmentos(xa, y + 4, wb, 1, COLOR[prov], alto=22, celdas=max(3, round(dur / 6))))
        s.append(f'<text x="{xa+wb+8:.0f}" y="{y+20}" fill="{TEXTO}" font-size="12.5" font-weight="700">{coma(dur)} s'
                 f'<tspan fill="{TENUE}" font-weight="400">  ·  {miles(tok)} tokens</tspan></text>')
    xf = x0 + w * d["pared"] / maximo
    s.append(f'<line x1="{xf:.0f}" y1="{top-14}" x2="{xf:.0f}" y2="{top+len(d["pasos"])*fila-4}" stroke="#F5B800" stroke-width="2" stroke-dasharray="4 3"/>')
    pie_y = top + len(d["pasos"]) * fila + 44
    s.append(f'<rect x="28" y="{pie_y-17}" width="250" height="26" rx="13" fill="#F5B800"/>'
             f'<text x="153" y="{pie_y+1}" fill="#1B1B1F" font-size="14" font-weight="800" text-anchor="middle">'
             f'Total: {coma(d["pared"])} s · {miles(tokens)} tokens</text>')
    s.append(f'<text x="296" y="{pie_y}" fill="{TENUE}" font-size="11.5">1 corrida, 28-11-2026. Tokens de salida que informa '
             f'cada CLI; varían entre corridas aunque el trabajo sea el mismo.</text>')
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    aqui = Path(__file__).parent
    (aqui / "tokens-durableq.svg").write_text(grafico_tokens(), encoding="utf-8")
    (aqui / "cuota-numeric-range.svg").write_text(grafico_cuota(), encoding="utf-8")
    for modo in OLA:
        (aqui / f"ola-{modo}.svg").write_text(grafico_ola(modo), encoding="utf-8")
    print("ok")
