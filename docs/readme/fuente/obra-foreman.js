import { hex, mix, rng, sparkle, TAU } from "../../core/index.js";

// Una obra: Clawd (la mascota de Claude Code) y dos obreros martillan la misma viga, desfasados: tac, tac, tac.
// Codex y Gemini van con el color de su proveedor, sin logos.
export const meta = {
  name: "Obra foreman",
  desc: "A building site: Clawd and two hard-hat workers hammer the same steel girder in turn under a swinging crane hook; each blow throws a flash, sparks and dust.",
  tags: ["ui", "loop", "construction"],
  size: [240, 84],
  origin: [120, 66],
  duration: 2.4,
  loop: true,
  fps: 30,
  bg: "dark",
  options: {
    seed: 7,
    workers: [
      { name: "CLAUDE", kind: "clawd", vest: ["#7a3220", "#d97757", "#f0a385"], hat: ["#b8892a", "#f2c14e", "#fff1b0"] },
      { name: "CODEX", kind: "human", vest: ["#0b4f3e", "#10a37f", "#6fe0bd"], hat: ["#0b4f3e", "#10a37f", "#9af0d4"], skin: "#c98b6c" },
      { name: "GEMINI", kind: "human", vest: ["#30307a", "#5b6cf0", "#a9b4ff"], hat: ["#30307a", "#5b6cf0", "#c9d0ff"], skin: "#8d5a3b" },
    ],
  },
};

// Obrero: casco con cresta (W), ala (B), cara mirando a la derecha, chaleco con franjas reflectantes (g).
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
  poses: { up: { hand: [5, 0], head: [2, -4] }, mid: { hand: [11, 4], head: [14, 1] }, down: { hand: [11, 11], head: [15, 14] } },
};
// Clawd: cuerpo naranja, dos ojos, brazo de atrás, cuatro patitas; con casco.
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
  poses: { up: { hand: [8, -2], head: [6, -6] }, mid: { hand: [13, 2], head: [16, -1] }, down: { hand: [13, 6], head: [16, 8] } },
};
const PERIOD = 0.8, HIT = 0.6, K = 2, GIRDER = -6;
const STEEL = { dark: hex("#2b2f3a"), mid: hex("#4c5466"), lite: hex("#7d879c"), rivet: hex("#a9b3c8") };
const SCAFF = hex("#262a3a"), SCAFF_HI = hex("#30364a");
const WOOD = hex("#8a5a32"), METAL = hex("#9aa3b5"), METAL_HI = hex("#e8ecf5"), INK = hex("#0c0a12");

const poseOf = (ph) => (ph < 0.45 ? "up" : ph < HIT ? "mid" : ph < 0.8 ? "down" : ph < 0.9 ? "mid" : "up");

function fondo(p, t) {
  // andamio tenue y gancho de grua que se balancea
  for (const x of [-112, -40, 40, 112]) p.rect(x - 1, -64, 2, 58, SCAFF);
  for (const y of [-58, -34]) p.rect(-112, y, 224, 2, SCAFF);
  p.line(-112, -34, -40, -58, SCAFF_HI);
  p.line(40, -58, 112, -34, SCAFF_HI);
  const sw = Math.sin((t / meta.duration) * TAU) * 3, hx = 4 + sw;
  p.line(4, -66, hx, -46, hex("#5c6478"));
  p.rect(hx - 2, -46, 4, 3, STEEL.lite);
  p.line(hx, -43, hx, -39, STEEL.lite);
  p.line(hx, -39, hx + 3, -40, STEEL.lite);
}

function viga(p) {
  p.rect(-114, GIRDER, 228, 6, STEEL.mid);
  p.rect(-114, GIRDER, 228, 1, STEEL.lite);
  p.rect(-114, -1, 228, 1, STEEL.dark);
  for (let x = -110; x < 114; x += 12) p.px(x, GIRDER + 3, STEEL.rivet);
}

function brazo(p, L, b, pose, skin, sleeve) {
  const [sx, sy] = L(...b.shoulder), [hx, hy] = L(...pose.hand), [mx, my] = L(...pose.head);
  p.beam(sx, sy, hx, hy, 3, sleeve);
  p.beam(hx, hy, mx, my, 2, WOOD);
  p.rect(mx - 3, my - 3, 6, 6, INK);
  p.rect(mx - 2, my - 2, 4, 4, METAL);
  p.rect(mx - 2, my - 2, 4, 1, METAL_HI);
  p.rect(hx - 1, hy - 1, 3, 3, skin);
}

function golpe(p, cx, cy, age, V, seed, i) {
  if (age >= 0.45) return;
  if (age < 0.1) {
    sparkle(p, cx, cy - 2, 6 * (1 - age / 0.1) + 1, hex("#ffffff"), hex("#ffd65a"), 0.9);
    p.glow(cx, cy - 2, 22, hex("#fff1c0"), 0.8 * (1 - age / 0.1));
  }
  p.glow(cx, cy - 1, 10, V[1], 0.35 * (1 - age / 0.45));
  const R = rng(seed, i, 17);
  for (let s = 0; s < 11; s++) {
    const a = -Math.PI / 2 + (R.next() - 0.5) * 2.4, sp = 55 + R.next() * 80, life = 0.2 + R.next() * 0.22;
    if (age > life) continue;
    const k = age / life, px = cx + Math.cos(a) * sp * age, py = cy - 2 + Math.sin(a) * sp * age + 280 * age * age;
    if (py > cy) continue;
    const c = k < 0.35 ? hex("#ffffff") : k < 0.7 ? hex("#ffd65a") : hex("#ff8a2a");
    p.px(px, py, c);
    p.px(px - Math.cos(a) * 1.4, py - Math.sin(a) * 1.4, mix(c, hex("#ff8a2a"), 0.6));
    p.glow(px, py, 3, c, 0.5 * (1 - k));
  }
  const d = age / 0.45, polvo = hex("#b9b0a2");
  for (let m = 0; m < 8; m++) {  // motas de polvo que se abren y suben
    const dir = m % 2 ? 1 : -1, r = 3 + (m >> 1) * 2;
    p.dot(cx + dir * (r + d * (6 + m)), cy - 1 - d * (2 + (m % 3) * 2), polvo, 0.7 * (1 - d));
  }
}

export function draw(p, t, o) {
  fondo(p, t);
  viga(p);
  o.workers.forEach((w, i) => {
    const b = w.kind === "clawd" ? CLAWD : HUMAN, x = (i - 1) * 76 - 10, ph = (((t / PERIOD + i / 3) % 1) + 1) % 1;
    const nombre = poseOf(ph), pose = b.poses[nombre], down = nombre === "down";
    const h = b.rows.length * K, x0 = x - 12, y0 = -h + (down ? 1 : 0), L = (cx, cy) => [x0 + cx * K, y0 + cy * K];
    const V = w.vest.map(hex), skin = hex(w.skin ?? w.vest[1]), sleeve = w.kind === "clawd" ? V[1] : V[1];
    const pal = {
      H: w.hat[1], W: w.hat[2], B: w.hat[0], s: w.skin, S: mix(skin, INK, 0.3), e: "#0c0a12",
      V: w.vest[1], v: w.vest[0], g: "#f5e9a0", b: "#3a2a20", p: "#38334a", o: "#5a3a2a",
      C: w.vest[1], c: w.vest[0], A: w.vest[0],
    };
    p.disc(x, -5, 7, INK, 0.35);
    if (nombre === "up") brazo(p, L, b, pose, skin, sleeve); // con el martillo en alto, el brazo va detras de la cabeza
    p.sprite(b.rows, pal, x0, y0, { scale: K });
    if (nombre !== "up") brazo(p, L, b, pose, skin, sleeve);
    const age = ((((ph - HIT) % 1) + 1) % 1) * PERIOD, [cx] = L(...b.poses.down.head);
    golpe(p, cx, GIRDER, age, V, o.seed, i);
    p.text(w.name, x, 5, V[2], { font: "mini", align: "center" });
  });
}

for (const b of [HUMAN, CLAWD]) {
  if (b.rows.some((r) => r.length !== b.rows[0].length)) throw new Error("obra-foreman: filas del sprite con largos distintos");
}
