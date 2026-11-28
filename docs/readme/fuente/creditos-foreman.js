import { ease, hex, lerp, rng, sparkle, TAU } from "../../core/index.js";
import { WORKERS, worker, hitPoint, impact, floor, swing, codeBlock, INK } from "./_foreman.js";

// Cierre y agradecimiento: los tres obreros terminan una pequena pared de bloques de codigo
// y levantan entre todos un cartel GRACIAS con confeti y chispas de celebracion.
export const meta = {
  name: "Creditos foreman",
  desc: "The three workers finish building a small wall of code blocks and lift a GRACIAS banner together amid celebratory confetti and sparkles.",
  tags: ["ui", "loop", "celebration"],
  size: [240, 112],
  origin: [120, 96],
  duration: 4.0,
  loop: true,
  fps: 30,
  bg: "dark",
  options: { seed: 23 },
};

const SINTAXIS = ["#c792ea", "#82aaff", "#c3e88d", "#f78c6c", "#89ddff", "#ffcb6b"];
const CONFETTI_COLORS = ["#f0a385", "#f2c14e", "#6fe0bd", "#a9b4ff", "#ffffff", "#ffcb6b"];

// handDx/handY are the raised-hand coordinates in pose "up" relative to worker x
const EQUIPO = [
  { id: "claude", workX: -72, celebX: -48, handDx: 4, handY: -24 },
  { id: "codex", workX: -20, celebX: 0, handDx: -2, handY: -36 },
  { id: "gemini", workX: 32, celebX: 48, handDx: -2, handY: -36 },
];

const SWING_PERIOD = 0.56;

// Code brick identical in style to codeBlock, stackable at any yBottom
function codeBrick(p, x, yBottom, w, h, lineas, seed, { flash = 0 } = {}) {
  const x0 = Math.round(x - w / 2);
  const y0 = Math.round(yBottom - h);
  p.rect(x0 - 1, y0 - 1, w + 2, h + 2, INK);
  p.rect(x0, y0, w, h, hex("#1e2433"));
  p.rect(x0, y0, w, 2, hex("#3a4258"));
  p.rect(x0, y0 + 2, 3, h - 2, hex("#151a26"));
  const R = rng(seed, 5, 3);
  const max = Math.floor((h - 4) / 2);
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

function drawWall(p, t, wallFlash) {
  const bottomFlash = wallFlash * 0.45;
  // Base row on floor using codeBlock
  codeBlock(p, -36, 34, 12, 4, 31, { flash: bottomFlash });
  codeBlock(p, 0, 34, 12, 4, 32, { flash: bottomFlash });
  codeBlock(p, 36, 34, 12, 4, 33, { flash: bottomFlash });

  // Second row being finished during Phase 1, resets cleanly at loop end
  let topLines = 1;
  if (t >= 0.32 && t < 0.88) topLines = 2;
  else if (t >= 0.88 && t < 3.72) topLines = 4;
  else if (t >= 3.72 && t < 3.88) topLines = 2;

  codeBrick(p, -18, -19, 34, 12, topLines, 34, { flash: wallFlash });
  codeBrick(p, 18, -19, 34, 12, topLines, 35, { flash: wallFlash });
}

function drawBanner(p, yTop, a, pulse) {
  if (a <= 0.02) return;
  const w = 122;
  const h = 21;
  const x0 = Math.round(-w / 2);
  const y0 = Math.round(yTop);

  // Bounded glow so it stays strictly inside canvas (top = -96)
  p.glow(-32, y0 + 11, 18, hex("#f2c14e"), (0.28 + 0.1 * pulse) * a);
  p.glow(0, y0 + 11, 18, hex("#f2c14e"), (0.35 + 0.12 * pulse) * a);
  p.glow(32, y0 + 11, 18, hex("#f2c14e"), (0.28 + 0.1 * pulse) * a);

  // Banner frame
  p.rect(x0 - 1, y0 - 1, w + 2, h + 2, INK, a);
  p.rect(x0, y0, w, h, hex("#1a2034"), a);
  // Gold border trim
  p.rect(x0, y0, w, 2, hex("#f2c14e"), a);
  p.rect(x0, y0 + h - 2, w, 2, hex("#b8892a"), a);
  p.rect(x0, y0, 2, h, hex("#f2c14e"), a);
  p.rect(x0 + w - 2, y0, 2, h, hex("#f2c14e"), a);
  // Corner rivets
  for (const rx of [x0 + 4, x0 + w - 5]) {
    for (const ry of [y0 + 4, y0 + h - 5]) {
      p.px(rx, ry, hex("#fff1b0"), a);
    }
  }
  // Three colored accent dots on each side (the 3 agents)
  p.rect(x0 + 10, y0 + 9, 3, 3, hex("#d97757"), a);
  p.rect(x0 + 15, y0 + 9, 3, 3, hex("#10a37f"), a);
  p.rect(x0 + 20, y0 + 9, 3, 3, hex("#5b6cf0"), a);
  p.rect(x0 + w - 23, y0 + 9, 3, 3, hex("#d97757"), a);
  p.rect(x0 + w - 18, y0 + 9, 3, 3, hex("#10a37f"), a);
  p.rect(x0 + w - 13, y0 + 9, 3, 3, hex("#5b6cf0"), a);

  // Main GRACIAS text (scale 2 -> 54px wide, 10px tall)
  p.text("GRACIAS", 0, y0 + 6, hex("#fff6cc"), {
    font: "mini",
    scale: 2,
    align: "center",
    shadow: hex("#b8892a"),
    a,
  });
}

function drawConfetti(p, t, seed) {
  const start = 1.6;
  const end = 3.7;
  if (t < start || t > end) return;

  const R = rng(seed, 41, 7);
  for (let i = 0; i < 42; i++) {
    const delay = R.next() * 0.55;
    const life = 1.2 + R.next() * 0.7;
    const age = t - start - delay;
    const side = i % 2 === 0 ? -1 : 1;
    const ox = side * (42 + R.next() * 22);
    const oy = -44 - R.next() * 14;
    const vx = side * (8 + R.next() * 26) + (R.next() - 0.5) * 26;
    const vy = -48 - R.next() * 34;
    const color = hex(CONFETTI_COLORS[Math.floor(R.next() * CONFETTI_COLORS.length)]);
    const swayFreq = 4 + R.next() * 5;
    const swayAmp = 4 + R.next() * 5;
    const big = R.next() > 0.35;

    if (age < 0 || age > life) continue;
    const u = age / life;
    const globalFade = t > 3.35 ? Math.max(0, (end - t) / (end - 3.35)) : 1;
    const a = Math.min(1, (1 - u) * 1.5) * globalFade;

    const px = ox + vx * age * (1 - 0.28 * u) + Math.sin(age * swayFreq + i) * swayAmp;
    const py = oy + vy * age + 64 * age * age;
    if (py > -6 || py < -90 || px < -114 || px > 114) continue;

    if (big) {
      const flip = Math.floor(age * 9 + i) % 2;
      p.rect(Math.round(px), Math.round(py), 2, flip ? 2 : 1, color, a);
    } else {
      p.px(px, py, color, a);
    }
    if (u < 0.3 && py > -86 && Math.abs(px) < 110) {
      p.glow(px, py, 3, color, 0.3 * (1 - u / 0.3) * a);
    }
  }
}

export function draw(p, t, o) {
  // Subtle dark scaffolding pillars matching obra-foreman aesthetic
  const scaff = hex("#222636");
  const scaffHi = hex("#2b3044");
  for (const sx of [-108, 108]) p.rect(sx - 1, -86, 2, 80, scaff);
  p.rect(-108, -82, 216, 1, scaff);
  p.line(-108, -62, -92, -82, scaffHi);
  p.line(92, -82, 108, -62, scaffHi);

  floor(p);

  // Wall flash synced to the two hammer downbeats (0.37s and 0.93s)
  const hit1Age = t - 0.37;
  const hit2Age = t - 0.93;
  const wallFlash =
    (hit1Age >= 0 && hit1Age < 0.08 ? 1 - hit1Age / 0.08 : 0) +
    (hit2Age >= 0 && hit2Age < 0.12 ? 1 - hit2Age / 0.12 : 0);

  drawWall(p, t, Math.min(1, wallFlash));

  // Banner lift timing
  const liftStart = 1.42;
  const liftEnd = 1.84;
  const lowerStart = 3.5;
  const lowerEnd = 3.86;
  let bannerU = 0;
  if (t >= liftStart && t < liftEnd) bannerU = ease.outBack((t - liftStart) / (liftEnd - liftStart));
  else if (t >= liftEnd && t < lowerStart) bannerU = 1;
  else if (t >= lowerStart && t < lowerEnd) bannerU = 1 - ease.inCubic((t - lowerStart) / (lowerEnd - lowerStart));

  // Warm celebratory floor glow while banner is raised
  if (bannerU > 0.2) {
    p.glow(0, -10, 26, hex("#f2c14e"), 0.14 * bannerU);
  }

  const bob = bannerU >= 0.95 ? Math.round(Math.sin((t - liftEnd) * TAU * 1.5) * 1.5) : 0;
  const bannerY = lerp(-46, -77, bannerU) + bob;

  // Compute each worker's frame state first so poles align to their exact raised hand
  const states = EQUIPO.map((m, i) => {
    let x = m.workX;
    let pose = "idle";
    let tool = true;
    let dy = 0;

    if (t < 0.08) {
      pose = "idle";
    } else if (t < 1.18) {
      const ph = (((t - 0.08) / SWING_PERIOD) + i * 0.05) % 1;
      pose = swing(ph);
    } else if (t < 1.48) {
      const u = ease.inOutCubic((t - 1.18) / 0.30);
      x = Math.round(lerp(m.workX, m.celebX, u));
      pose = "idle";
      tool = false;
      dy = -(Math.floor(t * 10) % 2);
    } else if (t < 3.55) {
      x = m.celebX;
      pose = "up";
      tool = false;
      const hopPhase = ((t - 1.65) * 2.2 + i * 0.25) % 1;
      dy = t >= 1.65 && hopPhase < 0.35 ? -Math.round(Math.sin((hopPhase / 0.35) * Math.PI) * 3) : 0;
    } else if (t < 3.92) {
      const u = ease.inOutCubic((t - 3.55) / 0.37);
      x = Math.round(lerp(m.celebX, m.workX, u));
      pose = "idle";
      tool = u > 0.55;
      dy = -(Math.floor(t * 10) % 2);
    } else {
      x = m.workX;
      pose = "idle";
      tool = true;
    }
    return { m, x, pose, tool, dy };
  });

  // Draw support poles anchored directly to each worker's raised hand
  if (bannerU > 0.08) {
    const poleA = Math.min(1, bannerU * 1.6);
    const poleTop = Math.round(bannerY + 19);
    for (const st of states) {
      const hx = st.x + st.m.handDx;
      const hy = st.m.handY + st.dy;
      const len = Math.max(0, hy - poleTop + 1);
      if (len > 0) {
        p.rect(hx - 1, poleTop, 2, len, hex("#8a5a32"), poleA);
        p.rect(hx - 2, poleTop, 4, 2, hex("#b8892a"), poleA);
      }
    }
  }

  // Draw workers & hammer impacts
  states.forEach((st, i) => {
    const w = WORKERS[st.m.id];
    worker(p, w, st.x, st.pose, { dy: st.dy, tool: st.tool });

    if (t < 1.55) {
      const [hx] = hitPoint(w, st.m.workX);
      const hitY = i === 1 ? -31 : -19;
      const tHit1 = 0.08 + (0.6 - i * 0.05) * SWING_PERIOD;
      const tHit2 = tHit1 + SWING_PERIOD;
      impact(p, hx, hitY, t - tHit1, w.vest[1], o.seed, i);
      impact(p, hx, hitY, t - tHit2, w.vest[1], o.seed, i + 10);
    }
  });

  // Banner on top
  const pulse = 0.5 + 0.5 * Math.sin(t * TAU * 1.5);
  if (bannerU > 0.02) {
    drawBanner(p, bannerY, Math.min(1, bannerU * 1.6), pulse);
  }

  // Celebratory sparkles around banner (kept well inside canvas bounds)
  if (t >= 1.7 && t < 3.55) {
    const spots = [
      [-68, -74, 0.0],
      [68, -72, 0.25],
      [-56, -54, 0.5],
      [56, -54, 0.75],
      [0, -83, 0.4],
    ];
    for (const [sx, sy, off] of spots) {
      const u = (t * 1.4 + off) % 1;
      const k = Math.sin(u * Math.PI);
      if (k > 0.15) sparkle(p, sx, sy, 2 + k * 3.5, hex("#ffffff"), hex("#f2c14e"), k);
    }
  }

  // Confetti bursts
  drawConfetti(p, t, o.seed);
}
