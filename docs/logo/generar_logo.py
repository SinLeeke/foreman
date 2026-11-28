"""Genera docs/logo/foreman-logo.svg: casco de obra sobre una pila de fichas (tokens), con un canto de color por proveedor.

  python docs/logo/generar_logo.py
"""
from pathlib import Path

AM, AM_OS, AM_CL, ESTRIA, OS = "#F5B800", "#B98500", "#FFD84D", "#9A6E00", "#1B1B1F"
COLORES = ["#5B6CF0", "#10A37F", "#D97757"]  # fichas de abajo hacia arriba
FICHAS_Y = (196, 166, 136)                  # cara superior de cada ficha; 30 px entre fichas, 18 de canto


def franjas(y0, y1, paso=24, ancho=12):
    h = y1 - y0
    return "".join(f'<path fill="{AM}" d="M{x} {y1} L{x+h} {y0} H{x+h+ancho} L{x+ancho} {y1} Z"/>' for x in range(-h, 256, paso))


def ficha(cy, filo, rx=64, ry=16, g=18):
    canto = f'<path fill="{AM_OS}" d="M{128-rx} {cy} V{cy+g} A{rx} {ry} 0 0 0 {128+rx} {cy+g} V{cy} Z"/>'
    estrias = "".join(f'<rect x="{128-rx+4+i*8}" y="{cy+4}" width="2" height="{g-4}" fill="{ESTRIA}" opacity=".55"/>'
                      for i in range(16))
    color = (f'<path fill="{filo}" d="M{128-rx} {cy+7} V{cy+11} A{rx} {ry} 0 0 0 {128+rx} {cy+11} '
             f'V{cy+7} A{rx} {ry} 0 0 1 {128-rx} {cy+7} Z"/>')
    cara = (f'<ellipse cx="128" cy="{cy}" rx="{rx}" ry="{ry}" fill="{AM}"/>'
            f'<ellipse cx="128" cy="{cy}" rx="{rx-12}" ry="{ry-4}" fill="none" stroke="{AM_OS}" stroke-width="3"/>'
            f'<path fill="none" stroke="{AM_CL}" stroke-width="2.5" stroke-linecap="round" '
            f'd="M{128-rx+8} {cy-4} A{rx-8} {ry-4} 0 0 1 116 {cy-ry+2}"/>')
    return canto + estrias + color + cara


def brillo(x, y, s):
    k = s * 0.3
    return (f'<path fill="#FFF1B0" d="M{x} {y-s} L{x+k:.1f} {y-k:.1f} L{x+s} {y} L{x+k:.1f} {y+k:.1f} '
            f'L{x} {y+s} L{x-k:.1f} {y+k:.1f} L{x-s} {y} L{x-k:.1f} {y-k:.1f} Z"/>')


def logo():
    top = FICHAS_Y[-1]
    base = top - 2  # el ala del casco apoya en la ficha de arriba
    grilla = "".join(f'<path stroke="#263559" d="M{v} 8 V248 M8 {v} H248"/>' for v in range(24, 248, 24))
    pila = "".join(ficha(cy, c) for cy, c in zip(FICHAS_Y, COLORES))
    casco = f'''
  <path fill="#FFFFFF" d="M76 {base} A52 52 0 0 1 180 {base} Z"/>
  <g clip-path="url(#cupula)">
    <ellipse cx="198" cy="{base}" rx="54" ry="74" fill="#E6EAF2"/>
    <ellipse cx="206" cy="{base}" rx="44" ry="70" fill="#D3D9E5"/>
    <ellipse cx="92" cy="{base-28}" rx="9" ry="20" fill="#FFFFFF"/>
  </g>
  <path fill="#E9EDF4" d="M118 {base-51} Q128 {base-54} 138 {base-51} V{base} H118 Z"/>
  <path fill="#FFFFFF" d="M121 {base-48} Q128 {base-50} 132 {base-48} V{base} H121 Z"/>
  <rect x="94" y="{base-28}" width="22" height="14" rx="3" fill="#2B3550"/>
  <circle cx="99" cy="{base-21}" r="2.6" fill="#D97757"/><circle cx="105" cy="{base-21}" r="2.6" fill="#10A37F"/>
  <circle cx="111" cy="{base-21}" r="2.6" fill="#5B6CF0"/>
  <ellipse cx="128" cy="{base+4}" rx="70" ry="10" fill="#C3CAD7"/>
  <ellipse cx="128" cy="{base}" rx="70" ry="9" fill="#FFFFFF"/>'''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256" role="img" aria-labelledby="title">
  <title id="title">foreman: casco de obra sobre una pila de fichas</title>
  <defs>
    <clipPath id="tile"><rect x="8" y="8" width="240" height="240" rx="56"/></clipPath>
    <clipPath id="cupula"><path d="M76 {base} A52 52 0 0 1 180 {base} Z"/></clipPath>
  </defs>
  <rect x="8" y="8" width="240" height="240" rx="56" fill="#1E2A44"/>
  <g clip-path="url(#tile)">{grilla}<rect x="0" y="230" width="256" height="26" fill="{OS}"/>{franjas(230, 256)}</g>
  <ellipse cx="128" cy="{FICHAS_Y[0]+22}" rx="76" ry="9" fill="#000000" opacity=".3"/>
  {pila}{casco}
  {brillo(204, 58, 13)}{brillo(52, 88, 7)}{brillo(214, 108, 6)}
</svg>
'''


if __name__ == "__main__":
    salida = Path(__file__).with_name("foreman-logo.svg")
    salida.write_text(logo(), encoding="utf-8")
    print(salida)
