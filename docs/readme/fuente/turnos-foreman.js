import { hex, mix } from "../../core/index.js";
import { WORKERS, worker, hitPoint, impact, sheet, floor, swing, codeBlock } from "./_foreman.js";

// Turnos contados: cada golpe gasta un turno; aviso al 60 y 80 %, tope al 100 % y entonces escribe su traspaso.
export const meta = {
  name: "Turnos foreman",
  desc: "A worker hammers while a turn counter climbs to its cap, turning yellow, orange and red; at the cap he stops and writes his handoff note.",
  tags: ["ui", "loop"], size: [220, 104], origin: [110, 86], duration: 4.6, loop: true, fps: 30, bg: "dark", options: { seed: 5 },
};
const TOPE = 10, PASO = 0.3, INICIO = 0.2, FIN = INICIO + TOPE * PASO;

export function draw(p, t, o) {
  floor(p, -110, 110);
  const w = WORKERS.codex, x = -50;
  const n = Math.max(0, Math.min(TOPE, Math.floor((t - INICIO) / PASO) + 1));
  let pose = "idle";
  if (t >= INICIO && t < FIN) pose = swing(((t - INICIO) % PASO) / PASO);
  else if (t >= FIN + 0.3) pose = "hold";
  const [hx] = hitPoint(w, x);
  const tope = codeBlock(p, hx + 8, 32, 16, Math.ceil((n * 6) / TOPE), 4);
  worker(p, w, x, pose, { tool: t < FIN + 0.3 });
  for (let i = 0; i < TOPE; i++) impact(p, hx, tope, t - (INICIO + i * PASO + 0.6 * PASO), w.vest[1], o.seed, i);
  p.text(w.name, x, 5, hex(w.vest[2]), { font: "mini", align: "center" });

  const pct = (n / TOPE) * 100; // contador de turnos
  const c = pct >= 100 ? hex("#ff5a4a") : pct >= 80 ? hex("#ff9a3a") : pct >= 60 ? hex("#ffd65a") : hex("#8cf09a");
  const px = 22, py = -78, W = 70;
  p.rect(px - 2, py - 2, W + 4, 44, hex("#0c0a12"));
  p.rect(px - 1, py - 1, W + 2, 42, hex("#211b2d"));
  p.text("TURNOS", px + W / 2, py + 3, hex("#c9d0e0"), { font: "mini", align: "center" });
  p.text(`${n}/${TOPE}`, px + W / 2, py + 11, c, { font: "big", align: "center" });
  for (let i = 0; i < TOPE; i++) p.rect(px + 3 + i * 6.5, py + 26, 5, 6, i < n ? c : hex("#3a3350"));
  const aviso = pct >= 100 ? "TOPE" : pct >= 80 ? "AVISO 80%" : pct >= 60 ? "AVISO 60%" : "";
  if (aviso && (pct < 100 || Math.floor(t * 5) % 2)) p.text(aviso, px + W / 2, py + 35, c, { font: "mini", align: "center" });
  if (pct >= 100 && t < FIN + 0.15) p.glow(px + W / 2, py + 20, 40, c, 0.6);

  if (t >= FIN + 0.3) { // al tope deja el martillo y escribe el traspaso
    const u = Math.min(1, (t - FIN - 0.3) / 0.5);
    sheet(p, x + 10, -34 - u * 4, 12, 15, { lines: Math.ceil(u * 4) });
    p.text("TRASPASO", x + 16, -50, mix(hex("#fff1c0"), hex("#0c0a12"), 1 - u), { font: "mini", align: "center" });
  }
}
