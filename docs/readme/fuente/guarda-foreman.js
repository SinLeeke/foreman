import { hex } from "../../core/index.js";
import { WORKERS, worker, impact, file, lock, floor, swing } from "./_foreman.js";

// Cada uno en lo suyo: arregla su archivo asignado; cuando quiere tocar otro, el candado lo frena y vuelve.
export const meta = {
  name: "Guarda foreman",
  desc: "A worker fixes the file assigned to him; when he walks over to hammer another file a red padlock blocks him and he goes back.",
  tags: ["ui", "loop"], size: [240, 104], origin: [120, 86], duration: 4.0, loop: true, fps: 30, bg: "dark", options: { seed: 9 },
};
const A = -36, B = 34, C = 84, CASA = -72, VISITA = -2;

function xAt(t) {
  if (t < 1.6) return CASA;
  if (t < 2.2) return CASA + (VISITA - CASA) * ((t - 1.6) / 0.6);
  if (t < 3.2) return VISITA;
  if (t < 3.8) return VISITA + (CASA - VISITA) * ((t - 3.2) / 0.6);
  return CASA;
}

export function draw(p, t, o) {
  floor(p);
  const w = WORKERS.gemini, x = Math.round(xAt(t)), caminando = (t >= 1.6 && t < 2.2) || (t >= 3.2 && t < 3.8);
  const bloqueo = t >= 2.55 && t < 3.15;
  file(p, A, -6, "TUYO", "#3cc95c", { glow: t < 1.6 ? 0.35 : 0.15 });
  file(p, B, -6, "OTRO", bloqueo ? "#ff5a4a" : "#8c95a8");
  file(p, C, -6, "OTRO");
  let pose = "idle";
  if (t < 1.5) pose = swing((t % 0.75) / 0.75);
  else if (t >= 2.25 && t < 2.55) pose = t < 2.45 ? "up" : "mid";
  else if (bloqueo) pose = "mid";
  worker(p, w, x, pose, { dy: caminando ? -(Math.floor(t * 8) % 2) : 0 });
  [0.45, 1.2].forEach((g, n) => impact(p, A, -18, t - g, "#3cc95c", o.seed, n, { color: "#8cf09a" }));
  if (t >= 0.5 && t < 1.6) p.text("OK", A, -36, hex("#8cf09a"), { font: "mini", align: "center" });
  if (bloqueo) {
    lock(p, B, -34, 1);
    p.text("NO ES TUYO", B, -56, hex("#ff8a7a"), { font: "mini", align: "center" });
  }
  p.text(w.name, x, 5, hex(w.vest[2]), { font: "mini", align: "center" });
}
