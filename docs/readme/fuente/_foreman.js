import { hex, mix, rng, sparkle } from "../../core/index.js";

// Piezas compartidas por las escenas de foreman: obreros (Clawd y dos obreros de casco), martillo, golpes,
// hojas, barras de cuota, archivos y candado. Coordenadas locales: piso en y = 0, x hacia la derecha.

export const WORKERS = {
  claude: { name: "CLAUDE", kind: "clawd", vest: ["#7a3220", "#d97757", "#f0a385"], hat: ["#b8892a", "#f2c14e", "#fff1b0"] },
  codex: { name: "CODEX", kind: "human", vest: ["#0b4f3e", "#10a37f", "#6fe0bd"], hat: ["#0b4f3e", "#10a37f", "#9af0d4"], skin: "#c98b6c" },
  gemini: { name: "GEMINI", kind: "human", vest: ["#30307a", "#5b6cf0", "#a9b4ff"], hat: ["#30307a", "#5b6cf0", "#c9d0ff"], skin: "#8d5a3b" },
};

const HUMAN = {
  rows: [
    "....HHHH....",
    "...HWHHHHH..",
    "...HWHHHHH..",
    "..BBBBBBBBBB",
    "...ssssss...",
    "...ssssess..",
    "...sssssss..",
    "....SSSS....",
    "...VVVVVV...",
    "..VgVVVVgV..",
    "..VVVVVVVV..",
    "..vVVVVVVv..",
    "...bbbbbb...",
    "...pp..pp...",
    "...pp..pp...",
    "...pp..pp...",
    "..ooo.ooo...",
    "..ooo.ooo...",
  ],
  shoulder: [8, 9],
  poses: {
    up: { hand: [5, 0], head: [2, -4] }, mid: { hand: [11, 4], head: [14, 1] }, down: { hand: [11, 11], head: [15, 14] },
    idle: { hand: [9, 13], head: [9, 17] }, hold: { hand: [12, 8] },
  },
};
const CLAWD = {
  rows: [
    "....HHHH.....",
    "...HWHHHH....",
    "..BBBBBBBBB..",
    "..CCCCCCCCC..",
    "..CCeCCCeCC..",
    "..CCeCCCeCC..",
    "AACCCCCCCCC..",
    "..cCCCCCCCc..",
    "..C.C...C.C..",
    "..C.C...C.C..",
  ],
  shoulder: [10, 6],
  poses: {
    up: { hand: [8, -2], head: [6, -6] }, mid: { hand: [13, 2], head: [16, -1] }, down: { hand: [13, 6], head: [16, 8] },
    idle: { hand: [12, 7], head: [13, 9] }, hold: { hand: [13, 4] },
  },
};
export const K = 2;
export const INK = hex("#0c0a12");
const WOOD = hex("#8a5a32"), METAL = hex("#9aa3b5"), METAL_HI = hex("#e8ecf5");

export const bodyOf = (w) => (w.kind === "clawd" ? CLAWD : HUMAN);
/** Pose del martillo segun la fase de un golpe (0..1, golpe en 0.6). */
export const swing = (ph) => (ph < 0.45 ? "up" : ph < 0.6 ? "mid" : ph < 0.8 ? "down" : ph < 0.9 ? "mid" : "up");
/** Altura del obrero en px. */
export const heightOf = (w) => bodyOf(w).rows.length * K;

/** Dibuja un obrero con los pies en (x, 0). pose: up|mid|down|idle|hold|none. Devuelve la funcion celda -> local. */
export function worker(p, w, x, pose = "idle", { dy = 0, tool = true } = {}) {
  const b = bodyOf(w), x0 = x - 12, y0 = -heightOf(w) + dy + (pose === "down" ? 1 : 0);
  const L = (cx, cy) => [x0 + cx * K, y0 + cy * K];
  const V = w.vest.map(hex), skin = hex(w.skin ?? w.vest[1]);
  const pal = {
    H: w.hat[1], W: w.hat[2], B: w.hat[0], s: w.skin, S: mix(skin, INK, 0.3), e: "#0c0a12",
    V: w.vest[1], v: w.vest[0], g: "#f5e9a0", b: "#3a2a20", p: "#38334a", o: "#5a3a2a", C: w.vest[1], c: w.vest[0], A: w.vest[0],
  };
  const P = b.poses[pose];
  const arm = () => {
    if (!P) return;
    const [sx, sy] = L(...b.shoulder), [hx, hy] = L(...P.hand);
    p.beam(sx, sy, hx, hy, 3, V[1]);
    if (tool && P.head) {
      const [mx, my] = L(...P.head);
      p.beam(hx, hy, mx, my, 2, WOOD);
      p.rect(mx - 3, my - 3, 6, 6, INK);
      p.rect(mx - 2, my - 2, 4, 4, METAL);
      p.rect(mx - 2, my - 2, 4, 1, METAL_HI);
    }
    p.rect(hx - 1, hy - 1, 3, 3, skin);
  };
  p.disc(x, -1, 7, INK, 0.3);
  if (pose === "up") arm(); // martillo en alto: el brazo va detras de la cabeza
  p.sprite(b.rows, pal, x0, y0, { scale: K });
  if (pose !== "up") arm();
  return L;
}

/** Punto donde pega el martillo de un obrero parado en x. */
export function hitPoint(w, x) {
  const b = bodyOf(w), [cx, cy] = b.poses.down.head;
  return [x - 12 + cx * K, -heightOf(w) + 1 + cy * K];
}

/** Destello, chispas y motas de polvo durante 0.45 s tras un golpe en (cx, cy). */
export function impact(p, cx, cy, age, tint, seed, salt = 0, { color } = {}) {
  if (age < 0 || age >= 0.45) return;
  const c0 = color ? hex(color) : hex("#ffd65a");
  if (age < 0.1) {
    sparkle(p, cx, cy - 2, 6 * (1 - age / 0.1) + 1, hex("#ffffff"), c0, 0.9);
    p.glow(cx, cy - 2, 20, color ? c0 : hex("#fff1c0"), 0.8 * (1 - age / 0.1));
  }
  p.glow(cx, cy - 1, 10, hex(tint), 0.35 * (1 - age / 0.45));
  const R = rng(seed, salt, 17);
  for (let s = 0; s < 10; s++) {
    const a = -Math.PI / 2 + (R.next() - 0.5) * 2.4, sp = 50 + R.next() * 75, life = 0.2 + R.next() * 0.22;
    if (age > life) continue;
    const k = age / life, px = cx + Math.cos(a) * sp * age, py = cy - 2 + Math.sin(a) * sp * age + 280 * age * age;
    if (py > cy) continue;
    const c = k < 0.35 ? hex("#ffffff") : k < 0.7 ? c0 : mix(c0, hex("#ff8a2a"), 0.6);
    p.px(px, py, c);
    p.glow(px, py, 3, c, 0.5 * (1 - k));
  }
}

/** Hoja de papel con renglones; w x h en px, esquina superior izquierda en (x, y). */
export function sheet(p, x, y, w = 12, h = 15, { a = 1, lines = 4 } = {}) {
  x = Math.round(x); y = Math.round(y);
  p.rect(x + 1, y + 1, w, h, INK, 0.5 * a);
  p.rect(x, y, w, h, hex("#f4f1e8"), a);
  p.rect(x + w - 3, y, 3, 3, hex("#cfc8b6"), a);
  for (let i = 0; i < lines; i++) p.rect(x + 2, y + 3 + i * 3, w - 4 - (i % 2) * 3, 1, hex("#8c95a8"), a);
}

/** Barra de cuota segmentada (10 celdas) con el % escrito; centro en x, base en y. */
export function quotaBar(p, x, y, pct, colors, { blink = false, t = 0 } = {}) {
  const W = 34, cells = 10, cw = 3, x0 = Math.round(x - W / 2);
  const low = pct < 25, c = low ? hex("#ff5a4a") : hex(colors[1]), on = !(blink && low && Math.floor(t * 4) % 2);
  p.rect(x0 - 2, y - 7, W + 3, 9, INK);
  p.rect(x0 - 1, y - 6, W + 1, 7, hex("#2a2338"));
  for (let i = 0; i < cells; i++) {
    const lleno = i < Math.round((pct / 100) * cells);
    p.rect(x0 + i * (cw + 0.4) + 0.5, y - 5, cw, 5, lleno ? (on ? c : mix(c, INK, 0.6)) : hex("#3a3350"));
  }
  if (!low) p.rect(x0, y - 5, W - 2, 1, mix(hex(colors[2]), hex("#ffffff"), 0.3), 0.5);
  p.text(`${Math.round(pct)}%`, x, y - 15, low ? hex("#ff8a7a") : hex(colors[2]), { font: "mini", align: "center" });
}

/** Icono de archivo con su nombre debajo; centro en x, base en y. */
export function file(p, x, y, name, tone = "#8c95a8", { glow = 0 } = {}) {
  const w = 16, h = 20, x0 = Math.round(x - w / 2), y0 = y - h;
  if (glow) p.glow(x, y - h / 2, 18, hex(tone), glow);
  p.rect(x0, y0, w, h, INK);
  p.rect(x0 + 1, y0 + 1, w - 2, h - 2, hex("#e9edf4"));
  p.rect(x0 + w - 5, y0 + 1, 4, 4, hex("#c3cad7"));
  for (let i = 0; i < 4; i++) p.rect(x0 + 3, y0 + 7 + i * 3, w - 6 - (i % 2) * 3, 1, hex(tone));
  p.text(name, x, y + 4, hex("#c9d0e0"), { font: "mini", align: "center" });
}

/** Candado rojo (bloqueo) centrado en (x, y). */
export function lock(p, x, y, a = 1) {
  x = Math.round(x); y = Math.round(y);
  p.glow(x, y, 16, hex("#ff5a4a"), 0.5 * a);
  p.rect(x - 4, y - 11, 2, 6, hex("#c9cfda"), a);
  p.rect(x + 2, y - 11, 2, 6, hex("#c9cfda"), a);
  p.rect(x - 3, y - 12, 6, 2, hex("#c9cfda"), a);
  p.rect(x - 6, y - 5, 12, 10, hex("#d8343a"), a);
  p.rect(x - 6, y - 5, 12, 2, hex("#ff7a70"), a);
  p.rect(x - 1, y - 2, 2, 4, INK, a);
}

/** "z z" que suben, para un obrero sin cuota. */
export function zzz(p, x, y, t) {
  for (let i = 0; i < 3; i++) {
    const u = (t * 0.7 + i / 3) % 1;
    p.text("z", x + i * 3 + u * 4, y - u * 14, hex("#c9d0ff"), { font: "mini", a: 1 - u });
  }
}

/** Piso de obra: viga de acero de x0 a x1. */
export function floor(p, x0 = -120, x1 = 120) {
  p.rect(x0, -6, x1 - x0, 6, hex("#4c5466"));
  p.rect(x0, -6, x1 - x0, 1, hex("#7d879c"));
  p.rect(x0, -1, x1 - x0, 1, hex("#2b2f3a"));
  for (let x = x0 + 4; x < x1; x += 12) p.px(x, -3, hex("#a9b3c8"));
}

const SINTAXIS = ["#c792ea", "#82aaff", "#c3e88d", "#f78c6c", "#89ddff", "#ffcb6b"];
/**
 * Bloque de codigo apoyado en el piso: losa con fondo de editor y renglones de colores.
 * x centro, w x h en px, lineas = cuantas lineas de codigo se ven (crecen con cada golpe), seed para el largo de cada linea.
 * Devuelve la y de su cara superior (donde pega el martillo).
 */
export function codeBlock(p, x, w = 30, h = 14, lineas = 3, seed = 1, { flash = 0 } = {}) {
  const x0 = Math.round(x - w / 2), y0 = -6 - h;
  p.rect(x0 - 1, y0 - 1, w + 2, h + 2, INK);
  p.rect(x0, y0, w, h, hex("#1e2433"));
  p.rect(x0, y0, w, 2, hex("#3a4258"));
  p.rect(x0, y0 + 2, 3, h - 2, hex("#151a26"));
  const R = rng(seed, 5, 3), max = Math.floor((h - 4) / 2);
  for (let i = 0; i < Math.min(lineas, max); i++) {
    let cx = x0 + 5 + (i % 3 === 1 ? 2 : 0);
    const fin = x0 + w - 3;
    for (let k = 0; k < 3 && cx < fin; k++) {
      const largo = Math.min(fin - cx, 3 + Math.floor(R.next() * 7));
      p.rect(cx, y0 + 4 + i * 2, largo, 1, hex(SINTAXIS[Math.floor(R.next() * SINTAXIS.length)]));
      cx += largo + 2;
    }
  }
  if (flash > 0) p.rect(x0, y0, w, h, hex("#ffffff"), 0.6 * flash);
  return y0;
}
