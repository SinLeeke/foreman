import { hex } from "../../core/index.js";
import { WORKERS, worker, heightOf, hitPoint, impact, sheet, quotaBar, zzz, floor, swing, codeBlock } from "./_foreman.js";

// Cuota: el jefe revisa la barra de cada uno; al de 9 % no le da trabajo (duerme) y la tarea va al que tiene mas.
export const meta = {
  name: "Cuota foreman",
  desc: "Three workers with quota bars; the foreman checks each bar and the task sheet flies to the one with the most quota while the empty one sleeps.",
  tags: ["ui", "loop"], size: [240, 104], origin: [120, 86], duration: 3.0, loop: true, fps: 30, bg: "dark", options: { seed: 3 },
};
const EQUIPO = [["claude", -76, 82], ["codex", 0, 9], ["gemini", 76, 55]];
const ELEGIDO = 0, VUELO = [0.8, 1.35], GOLPES = [1.5, 2.05, 2.6];

export function draw(p, t, o) {
  floor(p);
  EQUIPO.forEach(([id, x, pct], i) => {
    const w = WORKERS[id], top = -heightOf(w);
    let pose = "idle";
    if (i === ELEGIDO && t >= VUELO[1]) {
      const g = GOLPES.findLast((g) => t >= g - 0.33);
      pose = g === undefined ? "hold" : swing(Math.min(1, (t - (g - 0.33)) / 0.55));
    }
    const [hx] = hitPoint(w, x), hechos = i === ELEGIDO ? GOLPES.filter((g) => t >= g).length : 0;
    const tope = codeBlock(p, hx + 6, 28, 12, 1 + hechos, 2 + i);
    worker(p, w, x, pose, { dy: pct < 25 ? 1 : 0 });
    const by = Math.min(top, -36) - 16;
    quotaBar(p, x, by, pct, w.vest, { blink: true, t });
    const k = Math.floor((t - 0.1) / 0.22); // el jefe revisa las barras una por una
    if (t >= 0.1 && t < 0.76 && k === i) {
      p.rect(x - 20, by - 9, 40, 1, hex("#ffffff"));
      p.rect(x - 20, by + 3, 40, 1, hex("#ffffff"));
      p.text(pct < 25 ? "NO" : "OK", x + 24, by - 6, pct < 25 ? hex("#ff8a7a") : hex("#8cf09a"), { font: "mini" });
    }
    if (pct < 25) zzz(p, x + 8, top - 2, t);
    p.text(w.name, x, 5, hex(w.vest[2]), { font: "mini", align: "center" });
    if (i === ELEGIDO) GOLPES.forEach((g, n) => impact(p, hx, tope, t - g, w.vest[1], o.seed, n));
  });
  if (t >= 0.55 && t < VUELO[1]) { // la tarea vuela al elegido
    const u = Math.max(0, (t - VUELO[0]) / (VUELO[1] - VUELO[0])), [, x] = EQUIPO[ELEGIDO];
    const sx = (x + 10) * u, sy = -92 + 62 * u - Math.sin(u * Math.PI) * 18;
    p.glow(sx + 6, sy + 7, 14, hex("#fff1c0"), 0.4);
    sheet(p, sx, sy);
    if (u === 0) p.text("TAREA", 6, -100, hex("#fff1c0"), { font: "mini", align: "center" });
  }
}
