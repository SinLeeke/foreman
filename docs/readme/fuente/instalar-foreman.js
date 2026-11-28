import { bump, hex, lerp, seg, smooth } from "../../core/index.js";
import { WORKERS, INK, codeBlock, floor, hitPoint, impact, swing, worker } from "./_foreman.js";

export const meta = {
  name: "Instalar foreman",
  desc: "A crane delivers a crate. Three workers hop out and build their first lines of code.",
  tags: ["ui", "loop", "construction"], size: [240, 104], origin: [120, 88], duration: 4.5,
  loop: true, fps: 30, bg: "dark", options: { seed: 7 },
};

const CRATE = -25;
const WOOD = ["#492b25", "#70432d", "#955e39", "#b57e48", "#dfaa66"].map(hex);
const STEEL = ["#262a3a", "#30364a", "#5c6478", "#a9b3c8"].map(hex);
const MINI = { font: "mini", align: "center" };
const CREW = [
  { w: WORKERS.claude, from: -43, x: -92, exit: 1.25 },
  { w: WORKERS.codex, from: -33, x: -14, exit: 1.36 },
  { w: WORKERS.gemini, from: -5, x: 63, exit: 1.53 },
];

function crane(p, top, t) {
  for (const x of [-109, 109]) p.rect(x - 1, -84, 3, 78, STEEL[0]);
  for (const y of [-84, -74]) p.rect(-110, y, 221, 2, STEEL[0]);
  for (let x = -109; x < 107; x += 24) p.line(x, -74, x + 24, -83, STEEL[1]);
  p.rect(CRATE - 8, -81, 16, 4, STEEL[2]);
  p.rect(CRATE - 6, -80, 12, 1, STEEL[3]);
  const slack = smooth(1.13, 1.47, t) - smooth(3.83, 4.12, t);
  const hook = top - 13 - Math.round(15 * slack);
  p.rect(CRATE, -77, 1, hook + 77, STEEL[2]);
  p.polyline([[CRATE, hook], [CRATE, hook + 4], [CRATE + 2, hook + 6], [CRATE + 5, hook + 5], [CRATE + 5, hook + 2]], STEEL[3]);
  const spread = 1 - smooth(0, 0.68, slack);
  if (spread > 0) {
    const end = hook + 6 + Math.round(7 * spread);
    p.line(CRATE + 2, hook + 6, CRATE + 2 - Math.round(25 * spread), end, STEEL[2]);
    p.line(CRATE + 2, hook + 6, CRATE + 2 + Math.round(22 * spread), end, STEEL[3]);
  }
}

function crateBack(p, top, open) {
  p.rect(CRATE - 31, top, 62, 34, INK);
  p.rect(CRATE - 30, top + 2, 60, 30, WOOD[0]);
  for (let y = top + 8; y < top + 30; y += 7) p.rect(CRATE - 29, y, 58, 1, WOOD[1]);
  p.rect(CRATE - 26, top + 4, 52, 21, INK, open);
  p.poly([[CRATE - 26, top + 25], [CRATE + 26, top + 25], [CRATE + 30, top + 32], [CRATE - 30, top + 32]], WOOD[1], open);
  p.line(CRATE - 26, top + 4, CRATE + 25, top + 4, WOOD[1], open);
  p.line(CRATE - 26, top + 25, CRATE + 25, top + 25, WOOD[0], open);
  for (const x of [CRATE - 29, CRATE + 27]) p.rect(x, top + 2, 2, 27, WOOD[2], open);
  p.rect(CRATE - 30, top, 60, 2, WOOD[4]);
}

function crateDoor(p, top, open) {
  const h = Math.round(32 - 27 * open), y = top + 34 - h;
  p.rect(CRATE - 31, y, 62, h, INK);
  p.rect(CRATE - 30, y + 1, 60, h - 2, WOOD[2]);
  for (let plank = 1; plank < 4; plank++) {
    const seam = y + Math.round(h * plank / 4);
    p.rect(CRATE - 29, seam, 58, 1, WOOD[1]);
  }
  for (const x of [CRATE - 27, CRATE + 22]) {
    p.rect(x, y + 1, 5, h - 2, WOOD[3]);
    p.px(x + 2, y + 2, WOOD[4]);
    p.px(x + 2, y + h - 3, WOOD[0]);
  }
  if (h >= 12) {
    const label = y + Math.floor((h - 9) / 2);
    p.rect(CRATE - 17, label, 34, 9, WOOD[4]);
    p.text("FOREMAN", CRATE, label + 2, WOOD[0], MINI);
  }
}

export function draw(p, t, o) {
  const top = -40 - Math.round(24 * (1 - smooth(0.05, 1.08, t) + smooth(4.12, 4.45, t)));
  const open = smooth(1.19, 1.46, t) - smooth(3.79, 4.09, t);
  crane(p, top, t);
  p.ellipse(CRATE, -7, 30, 2, INK, lerp(0.25, 0.75, seg(top, -64, -40)));
  floor(p);
  crateBack(p, top, open);
  crateDoor(p, top, open);

  const fade = p.fade;
  for (const [i, { w, from, x, exit }] of CREW.entries()) {
    const start = exit + 0.63;
    const travel = smooth(exit, start, t);
    if (t <= exit || t >= 3.91) continue;
    const returning = smooth(3.44, 3.91, t);
    const at = Math.round(lerp(lerp(from, x, travel), from, returning));
    const hop = 12 * bump(t, exit, exit + 0.37);
    const step = 2 * Math.abs(Math.sin(t * 26)) * (bump(t, exit + 0.3, start) + bump(t, 3.44, 3.91));
    const dy = -Math.round(hop + step);
    const [hx] = hitPoint(w, x);
    const workTime = Math.max(0, t - start);
    const period = 0.65;
    const hits = Math.floor(workTime / period + 0.4);
    const age = workTime - (hits - 0.4) * period;
    p.fade = fade * (1 - smooth(3.55, 3.83, t));
    if (t >= start) {
      p.fade *= smooth(start, start + 0.12, t);
      const top = codeBlock(p, hx + 5, 28, 12, 1 + hits, o.seed + i, { flash: hits ? 1 - seg(age, 0, 0.1) : 0 });
      if (hits) impact(p, hx, top, age, w.vest[1], o.seed, i);
    }
    const working = t >= start && t < 3.44;
    p.fade = fade * smooth(exit, exit + 0.12, t) * (1 - smooth(3.75, 3.91, t));
    worker(p, w, at, working ? swing((workTime / period) % 1) : "idle", { dy, tool: working });
  }
  p.fade = fade;
  if (t >= 3.79 && t < 3.91) crateDoor(p, top, open);
}
