import { hex } from "../../core/index.js";
import { WORKERS, worker, hitPoint, impact, sheet, floor, swing, codeBlock } from "./_foreman.js";

// Traspaso corto: al lado del primero hay una pila con toda la conversacion; al siguiente le pasa una sola hoja.
export const meta = {
  name: "Traspaso foreman",
  desc: "Next to the first worker sits a tall pile of papers (the whole conversation); he hands the next worker a single sheet, who catches it and gets to work.",
  tags: ["ui", "loop"], size: [240, 122], origin: [120, 104], duration: 3.4, loop: true, fps: 30, bg: "dark", options: { seed: 11 },
};
const IZQ = -64, DER = 70, VUELO = [0.7, 1.5], GOLPES = [1.95, 2.6];

export function draw(p, t, o) {
  floor(p);
  for (let i = 0; i < 16; i++) sheet(p, -106 + (i % 3) - 1, -20 - i * 4, 14, 18, { lines: 0 }); // toda la conversacion
  p.text("TODO EL", -99, -100, hex("#8c95a8"), { font: "mini", align: "center" });
  p.text("CONTEXTO", -99, -93, hex("#8c95a8"), { font: "mini", align: "center" });
  const c = WORKERS.claude, x = WORKERS.codex;
  worker(p, c, IZQ, t < VUELO[0] ? "hold" : "idle", { tool: false });
  if (t < VUELO[0]) sheet(p, IZQ + 14, -24, 10, 13);
  let pose = t >= VUELO[1] ? "hold" : "idle";
  const g = GOLPES.findLast((g) => t >= g - 0.33);
  if (g !== undefined) pose = swing(Math.min(1, (t - (g - 0.33)) / 0.55));
  const [hx] = hitPoint(x, DER), tope = codeBlock(p, hx + 6, 28, 12, 1 + GOLPES.filter((g) => t >= g).length, 6);
  worker(p, x, DER, pose);
  if (t >= VUELO[1] && t < GOLPES[0] - 0.33) sheet(p, DER + 12, -30, 10, 13);
  if (t >= VUELO[0] && t < VUELO[1]) {
    const u = (t - VUELO[0]) / (VUELO[1] - VUELO[0]);
    const sx = IZQ + 14 + (DER - 2 - IZQ - 14) * u, sy = -24 - 6 * u - Math.sin(u * Math.PI) * 30;
    p.glow(sx + 5, sy + 6, 14, hex("#fff1c0"), 0.45);
    sheet(p, sx, sy, 10, 13);
    p.text("1 HOJA", sx + 5, sy - 9, hex("#fff1c0"), { font: "mini", align: "center" });
  }
  GOLPES.forEach((g, n) => impact(p, hx, tope, t - g, x.vest[1], o.seed, n));
  p.text(c.name, IZQ, 5, hex(c.vest[2]), { font: "mini", align: "center" });
  p.text(x.name, DER, 5, hex(x.vest[2]), { font: "mini", align: "center" });
}
