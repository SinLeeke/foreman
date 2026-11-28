import { hex, TAU } from "../../core/index.js";
import { WORKERS, worker, hitPoint, impact, floor, swing, codeBlock } from "./_foreman.js";

// La obra: Clawd (mascota de Claude Code) y dos obreros martillan cada uno su bloque de codigo, por turnos;
// cada golpe agrega una linea de codigo. Codex y Gemini van con el color de su proveedor, sin logos.
export const meta = {
  name: "Obra foreman",
  desc: "A building site: Clawd and two hard-hat workers take turns hammering their own block of code under a swinging crane hook; every blow adds a line of code.",
  tags: ["ui", "loop", "construction"], size: [240, 90], origin: [120, 72], duration: 2.4, loop: true, fps: 30, bg: "dark",
  options: { seed: 7 },
};
const PERIOD = 0.8, HIT = 0.6, SCAFF = hex("#262a3a"), SCAFF_HI = hex("#30364a");
const EQUIPO = ["claude", "codex", "gemini"];

function fondo(p, t) { // andamio tenue y gancho de grua que se balancea
  for (const x of [-112, -40, 40, 112]) p.rect(x - 1, -70, 2, 64, SCAFF);
  for (const y of [-64, -38]) p.rect(-112, y, 224, 2, SCAFF);
  p.line(-112, -38, -40, -64, SCAFF_HI);
  p.line(40, -64, 112, -38, SCAFF_HI);
  const hx = 4 + Math.sin((t / meta.duration) * TAU) * 3;
  p.line(4, -72, hx, -52, hex("#5c6478"));
  p.rect(hx - 2, -52, 4, 3, hex("#7d879c"));
  p.line(hx, -49, hx, -45, hex("#7d879c"));
  p.line(hx, -45, hx + 3, -46, hex("#7d879c"));
}

export function draw(p, t, o) {
  fondo(p, t);
  floor(p);
  EQUIPO.forEach((id, i) => {
    const w = WORKERS[id], x = (i - 1) * 76 - 14, desfase = i / 3;
    const ph = (((t / PERIOD + desfase) % 1) + 1) % 1;
    const golpes = Math.floor(t / PERIOD + desfase - HIT) + 1; // golpes dados en este loop
    const age = ((((ph - HIT) % 1) + 1) % 1) * PERIOD;
    const [hx] = hitPoint(w, x);
    const top = codeBlock(p, hx + 6, 30, 12, 1 + Math.max(0, golpes), 3 + i, { flash: age < 0.08 ? 1 - age / 0.08 : 0 });
    worker(p, w, x, swing(ph));
    impact(p, hx, top, age, w.vest[1], o.seed, i);
    p.text(w.name, x + 6, 5, hex(w.vest[2]), { font: "mini", align: "center" });
  });
}
