import { ease, hex, lerp, mix, sparkle, TAU } from "../../core/index.js";
import { WORKERS, worker, hitPoint, impact, floor, swing, codeBlock, sheet, INK } from "./_foreman.js";

// Funciona en los tres: una sola hoja AGENTS.MD se reparte a Claude Code, Codex y Antigravity,
// y los tres se ponen a construir su bloque de codigo en paralelo.
export const meta = {
  name: "Agentes foreman",
  desc: "Three side-by-side workstations labeled CLAUDE CODE, CODEX and ANTIGRAVITY; one AGENTS.MD instruction sheet copies itself to all three workers, who then hammer their code blocks.",
  tags: ["ui", "loop", "agents"],
  size: [240, 116],
  origin: [120, 102],
  duration: 4.0,
  loop: true,
  fps: 30,
  bg: "dark",
  options: { seed: 11 },
};

const STATIONS = [
  { id: "claude", label: "CLAUDE CODE", sx: -78, signW: 60 },
  { id: "codex", label: "CODEX", sx: 0, signW: 40 },
  { id: "gemini", label: "ANTIGRAVITY", sx: 78, signW: 60 },
];

const MASTER_X = 0;
const MASTER_Y = -92;
const SIGN_Y = -69;
const PERIOD = 0.62;
const HIT = 0.6;

function signBoard(p, cx, y, w, label, colors, { glow = 0, ready = false } = {}) {
  const x0 = Math.round(cx - w / 2);
  const h = 11;
  if (glow > 0) p.glow(cx, y + 5, 18, hex(colors[1]), glow);
  p.rect(x0 - 1, y - 1, w + 2, h + 2, INK);
  p.rect(x0, y, w, h, hex("#1a1f2e"));
  p.rect(x0, y, w, 2, hex(colors[1]));
  p.rect(x0, y + h - 1, w, 1, hex("#2d344a"));
  p.text(label, cx, y + 4, hex(colors[2]), { font: "mini", align: "center" });
  // Small indicator LED on top-right corner when AGENTS.MD is loaded
  if (ready) {
    p.rect(x0 + w - 4, y + 3, 2, 2, hex("#8cf09a"));
    p.glow(x0 + w - 3, y + 4, 5, hex("#8cf09a"), 0.5);
  }
}

function booths(p) {
  const rail = hex("#262a3a");
  const hi = hex("#363d54");
  // Subtle overhead rail & station dividers
  p.rect(-112, SIGN_Y + 5, 224, 1, rail);
  for (const dx of [-39, 39]) {
    p.rect(dx, SIGN_Y + 6, 1, -6 - (SIGN_Y + 6), rail);
    p.px(dx, SIGN_Y + 6, hi);
  }
  // Faint distribution bus from master AGENTS.MD to the 3 booths
  p.rect(0, MASTER_Y + 7, 1, 7, rail);
  p.rect(-78, MASTER_Y + 14, 157, 1, rail);
  for (const st of STATIONS) p.rect(st.sx, MASTER_Y + 14, 1, SIGN_Y - (MASTER_Y + 14) - 1, rail);
}

function miniSheet(p, x, y) {
  x = Math.round(x);
  y = Math.round(y);
  p.rect(x + 1, y + 1, 8, 10, INK, 0.5);
  p.rect(x, y, 8, 10, hex("#f4f1e8"));
  p.rect(x + 6, y, 2, 2, hex("#cfc8b6"));
  for (let i = 0; i < 3; i++) p.rect(x + 1, y + 3 + i * 2, 5 - (i % 2), 1, hex("#8c95a8"));
}

export function draw(p, t, o) {
  booths(p);
  floor(p);

  // Master AGENTS.MD badge at top center (always solid for seamless loop)
  const splitPulse = t >= 0.35 && t < 0.78 ? 1 - (t - 0.35) / 0.43 : 0;
  const masterGlow = 0.22 + 0.08 * Math.sin((t / meta.duration) * TAU * 2) + 0.45 * splitPulse;

  p.glow(MASTER_X, MASTER_Y + 2, 16, hex("#f2c14e"), masterGlow);
  const pillW = 56;
  const px0 = Math.round(MASTER_X - pillW / 2);
  const py0 = MASTER_Y - 7;
  p.rect(px0 - 1, py0 - 1, pillW + 2, 15, INK);
  p.rect(px0, py0, pillW, 13, hex("#1e2334"));
  p.rect(px0, py0, pillW, 1, hex("#f2c14e"));
  sheet(p, px0 + 3, py0 + 2, 8, 9, { lines: 2 });
  p.text("AGENTS.MD", px0 + 14, py0 + 4, hex("#fff1b0"), { font: "mini" });

  // Pulse along distribution bus when splitting
  if (splitPulse > 0) {
    const busC = hex("#f2c14e");
    const span = Math.round(78 * ease.outCubic(1 - splitPulse));
    p.rect(-span, MASTER_Y + 14, span * 2 + 1, 1, busC, splitPulse * 0.9);
    sparkle(p, MASTER_X, MASTER_Y + 7, 3 + splitPulse * 5, hex("#ffffff"), busC, splitPulse);
  }

  // Draw stations, workers, code blocks, and flying copies
  STATIONS.forEach((st, i) => {
    const w = WORKERS[st.id];
    const wx = st.sx - 16;
    const [hx] = hitPoint(w, wx);
    const bx = st.sx + 12;
    const pinX = st.sx + 22;
    const pinY = -47;

    const launchT = 0.42 + i * 0.05;
    const arrT = 1.08 + i * 0.05;
    const workStart = 1.32;
    const workEnd = 3.65;

    const received = t >= arrT && t < 3.82;
    const working = t >= workStart && t < workEnd;

    // Flying copy of AGENTS.MD: drawn before signBoard so it never occludes station labels
    if (t >= launchT && t < arrT) {
      const u = (t - launchT) / (arrT - launchT);
      const fx = lerp(MASTER_X - 4, pinX, ease.inOutCubic(u));
      const fy = lerp(MASTER_Y + 6, pinY, ease.outQuad(u));

      for (let k = 1; k <= 5; k++) {
        const tu = Math.max(0, u - k * 0.045);
        const tx = lerp(MASTER_X, pinX + 4, ease.inOutCubic(tu));
        const ty = lerp(MASTER_Y + 10, pinY + 5, ease.outQuad(tu));
        p.px(tx, ty, mix(hex("#f2c14e"), hex(w.vest[2]), 0.35), (1 - k * 0.16) * 0.9);
      }

      p.glow(fx + 4, fy + 5, 9, hex("#f2c14e"), 0.45);
      miniSheet(p, fx, fy);
    }

    // Station overhead sign (drawn over flying sheet so text is always 100% legible)
    signBoard(p, st.sx, SIGN_Y, st.signW, st.label, w.vest, {
      glow: working ? 0.24 : 0.08,
      ready: received,
    });

    // Pinned copy in booth once received (crisp pop-in/pop-out, no noisy dither)
    if (received) {
      miniSheet(p, pinX, pinY);
      if (t - arrT < 0.28) {
        const k = 1 - (t - arrT) / 0.28;
        p.glow(pinX + 4, pinY + 5, 13, hex(w.vest[2]), 0.65 * k);
        sparkle(p, pinX + 4, pinY + 5, 5 * k + 1, hex("#ffffff"), hex("#f2c14e"), k);
      }
    } else if (t >= 3.82 && t < 3.96) {
      const k = 1 - (t - 3.82) / 0.14;
      sparkle(p, pinX + 4, pinY + 5, 3 * k, hex("#f4f1e8"), hex("#f2c14e"), k * 0.7);
    }

    // Worker pose & code block progress
    let pose = "idle";
    let lineas = 1;
    let flash = 0;
    let age = -1;

    if (t >= arrT - 0.12 && t < workStart) {
      pose = "hold";
    } else if (working) {
      const localT = t - workStart;
      const desfase = i * 0.22;
      const u = localT / PERIOD + desfase;
      const ph = ((u % 1) + 1) % 1;
      pose = swing(ph);
      const golpes = Math.floor(u - HIT) + 1;
      lineas = 1 + Math.max(0, Math.min(4, golpes));
      const a = (((ph - HIT) % 1) + 1) % 1;
      if (golpes > 0) {
        age = a * PERIOD;
        if (age < 0.07) flash = 1 - age / 0.07;
      }
    } else if (t >= workEnd) {
      const u = (t - workEnd) / (4.0 - workEnd);
      lineas = u < 0.35 ? 4 : u < 0.65 ? 2 : 1;
      pose = "idle";
    }

    const top = codeBlock(p, bx, 28, 13, lineas, 10 + i, { flash });
    worker(p, w, wx, pose);
    if (age >= 0) impact(p, hx, top, age, w.vest[1], o.seed, i);

    // Subtle progress bar under floor
    p.rect(st.sx - 12, 4, 24, 2, hex("#23283a"));
    if (received) {
      const fillW = working ? Math.round(6 + 18 * Math.min(1, (t - workStart) / (workEnd - workStart))) : 6;
      p.rect(st.sx - 12, 4, fillW, 2, hex(w.vest[1]));
      p.glow(st.sx - 12 + fillW, 5, 6, hex(w.vest[2]), 0.4);
    }
  });
}
