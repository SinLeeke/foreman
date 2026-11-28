import { bump, hex, lerp, seg, smooth, sparkle } from "../../core/index.js";
import { WORKERS, INK, codeBlock, floor, hitPoint, impact, swing, worker } from "./_foreman.js";

export const meta = {
  name: "Elegir modelo",
  desc: "A worker takes a model hard hat off a labeled rack, puts it on and goes to work on a code block.",
  tags: ["ui", "loop", "construction"], size: [240, 104], origin: [120, 88], duration: 4.5,
  loop: true, fps: 30, bg: "dark", options: { seed: 9 },
};

const MODEL = [
  { name: "SOL", x: -90, hat: ["#845825", "#e8ae42", "#ffed9e"] },
  { name: "TERRA", x: -61, hat: ["#794133", "#d47a5a", "#ffc7a8"] },
  { name: "NEON", x: -32, hat: ["#58367f", "#b877e4", "#f1c6ff"] },
  { name: "SONNET", x: -3, hat: ["#24517a", "#58b7f6", "#cff3ff"] },
];
const PICK = MODEL[3], W = WORKERS.codex, FITTED = { ...W, hat: PICK.hat };
const MINI = { font: "mini", align: "center" };
const STEEL = ["#252938", "#363e52", "#596479", "#8694ac"].map(hex);
const HOME = -42, REACH = -16, BENCH = 60, SHELF = -41;
const [HIT] = hitPoint(W, BENCH);

function hat(p, x, y, colors) {
  p.sprite(["..HHHH....", ".HWHHHHH..", ".HWHHHHH..", "BBBBBBBBBB"],
    { H: colors[1], W: colors[2], B: colors[0] }, x - 10, y, { scale: 2 });
}

function rack(p, select, taken) {
  for (const x of [-109, 14]) {
    p.rect(x, -71, 3, 65, STEEL[1]);
    p.rect(x, -71, 1, 65, STEEL[2]);
    p.rect(x - 3, -9, 9, 3, STEEL[2]);
  }
  p.rect(-109, -71, 126, 46, STEEL[0]);
  p.rect(-109, -71, 126, 2, STEEL[2]);
  p.rect(-109, -33, 126, 3, STEEL[2]);
  p.rect(-109, -33, 126, 1, STEEL[3]);
  for (const model of MODEL) {
    const { name, x, hat: colors } = model;
    const chosen = model === PICK;
    p.rect(x - 13, -66, 26, 10, INK);
    p.text(name, x, -64, hex(chosen && select > 0 ? colors[2] : "#b8c2d6"), MINI);
    p.rect(x - 1, -52, 2, 17, STEEL[1]);
    p.rect(x - 4, -44, 8, 2, STEEL[2]);
    if (chosen && select > 0) {
      p.rect(x - 12, -56, 24, 1, hex(colors[1]), select);
      p.glow(x, -39, 14, hex(colors[1]), select * 0.23);
    }
    if (!chosen || !taken) hat(p, x, SHELF, colors);
  }
}

export function draw(p, t, o) {
  const select = smooth(0.3, 0.56, t) - smooth(4.07, 4.32, t);
  const taken = t >= 0.71 && t < 4.08;
  const fitted = t >= 1.12 && t < 3.79;
  const transfer = smooth(0.71, 1.12, t) - smooth(3.79, 4.08, t);
  const step = smooth(0.13, 0.65, t) - smooth(4.08, 4.45, t);
  const walk = smooth(1.37, 2, t) - smooth(3.08, 3.74, t);
  const x = Math.round(lerp(lerp(HOME, REACH, step), BENCH, walk));
  const walking = (step > 0 && step < 1) || (walk > 0 && walk < 1);
  const dy = walking ? -Math.round(2 * Math.abs(Math.sin(t * 26))) : Math.round(2 * bump(t, 1.11, 1.3));
  const working = t >= 2 && t < 3.08;
  const phase = ((Math.max(t - 2, 0)) / 0.56) % 1;
  const hit = t < 2.896 ? 2.336 : 2.896;
  const age = t - hit;

  floor(p);
  rack(p, select, taken);
  const top = codeBlock(p, HIT + 7, 43, 12, 2, o.seed);
  if (t >= 2.336 && t < 4.25) {
    const fade = p.fade;
    p.fade *= 1 - smooth(3.83, 4.25, t);
    codeBlock(p, HIT + 7, 43, 12, 3 + Number(t >= 2.896), o.seed,
      { flash: 1 - seg(age, 0, 0.09) });
    p.fade = fade;
  }
  const reaching = (t >= 0.55 && t < 1.12) || (t >= 3.74 && t < 4.12);
  worker(p, fitted ? FITTED : W, x, working ? swing(phase) : reaching ? (transfer > 0.5 ? "up" : "mid") : "idle",
    { dy, tool: working });
  if (taken && !fitted) {
    const lift = Math.round(8 * Math.sin(Math.PI * transfer));
    hat(p, Math.round(lerp(PICK.x, REACH, transfer)), Math.round(lerp(SHELF, -36, transfer)) - lift, PICK.hat);
  }
  const glint = 1 - seg(t, 1.12, 1.32);
  if (t >= 1.12 && glint > 0) sparkle(p, x + 8, -36, 4 * glint + 1, hex(PICK.hat[2]), hex(PICK.hat[1]), glint);
  impact(p, HIT, top, age, PICK.hat[1], o.seed, Number(hit > 2.5));
  const name = fitted ? PICK.name : W.name;
  p.text(name, x + 1, 5, hex((fitted ? PICK.hat : W.hat)[2]), MINI);
}
