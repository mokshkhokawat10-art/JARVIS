/* ════════════════════════════════════════════════════════════════════
   orb.js — the visual heart of JARVIS
   - Arc-reactor orb: plasma core + 3 counter-rotating segmented rings
   - Background particle field with connective lines
   - Waveform strip reacting to speech/listening amplitude
   All driven by a tiny global state object that app.js / voice.js mutate.
   ════════════════════════════════════════════════════════════════════ */

window.JVis = {
  state: "idle",       // idle | listening | thinking | speaking
  amplitude: 0,        // 0..1, set by voice.js while speaking/listening
  mood: "calm",
  moodColor: { calm: "#4fd8ff", focused: "#ffc861", amused: "#9b8cff", alert: "#ff5d5d" },
  color() { return this.moodColor[this.mood] || "#4fd8ff"; },
};

const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ───────────────────────── particles ───────────────────────── */
(() => {
  const cv = document.getElementById("particles");
  const ctx = cv.getContext("2d");
  let W, H, pts = [];

  function resize() {
    W = cv.width = innerWidth;
    H = cv.height = innerHeight;
    const n = reduceMotion ? 0 : Math.min(90, Math.floor((W * H) / 22000));
    pts = Array.from({ length: n }, () => ({
      x: Math.random() * W, y: Math.random() * H,
      vx: (Math.random() - 0.5) * 0.25, vy: (Math.random() - 0.5) * 0.25,
      r: Math.random() * 1.6 + 0.4,
    }));
  }
  addEventListener("resize", resize); resize();

  function frame() {
    ctx.clearRect(0, 0, W, H);
    const col = JVis.color();
    for (const p of pts) {
      p.x += p.vx; p.y += p.vy;
      if (p.x < 0 || p.x > W) p.vx *= -1;
      if (p.y < 0 || p.y > H) p.vy *= -1;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, 7);
      ctx.fillStyle = col + "55";
      ctx.fill();
    }
    // connective lines
    ctx.strokeStyle = col + "18";
    ctx.lineWidth = 1;
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[i].x - pts[j].x, dy = pts[i].y - pts[j].y;
        const d2 = dx * dx + dy * dy;
        if (d2 < 110 * 110) {
          ctx.globalAlpha = 1 - Math.sqrt(d2) / 110;
          ctx.beginPath();
          ctx.moveTo(pts[i].x, pts[i].y);
          ctx.lineTo(pts[j].x, pts[j].y);
          ctx.stroke();
          ctx.globalAlpha = 1;
        }
      }
    }
    requestAnimationFrame(frame);
  }
  frame();
})();

/* ───────────────────────── arc-reactor orb ───────────────────────── */
(() => {
  const cv = document.getElementById("orb");
  const ctx = cv.getContext("2d");
  const S = cv.width;            // 520, square
  const C = S / 2;
  let t = 0;

  function ringSegments(radius, segments, gapFrac, rotation, width, color, alpha) {
    const arc = (Math.PI * 2) / segments;
    const gap = arc * gapFrac;
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.globalAlpha = alpha;
    for (let i = 0; i < segments; i++) {
      ctx.beginPath();
      ctx.arc(C, C, radius, rotation + i * arc, rotation + (i + 1) * arc - gap);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  function frame() {
    t += reduceMotion ? 0.002 : 0.016;
    ctx.clearRect(0, 0, S, S);
    const col = JVis.color();
    const amp = JVis.amplitude;

    // speed multipliers per state
    const speed =
      JVis.state === "thinking" ? 3.2 :
      JVis.state === "speaking" ? 1.8 :
      JVis.state === "listening" ? 1.3 : 1.0;

    const pulse = 1 + Math.sin(t * 2.2) * 0.025 + amp * 0.10;

    // glow halo
    const halo = ctx.createRadialGradient(C, C, 40, C, C, 230);
    halo.addColorStop(0, col + "30");
    halo.addColorStop(0.55, col + "10");
    halo.addColorStop(1, "transparent");
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, S, S);

    // plasma core
    const coreR = (54 + amp * 26) * pulse;
    const core = ctx.createRadialGradient(C, C, 4, C, C, coreR);
    core.addColorStop(0, "#ffffff");
    core.addColorStop(0.25, col);
    core.addColorStop(1, "transparent");
    ctx.fillStyle = core;
    ctx.beginPath(); ctx.arc(C, C, coreR, 0, 7); ctx.fill();

    // inner triangle hint (arc reactor mk I nod)
    ctx.save();
    ctx.translate(C, C);
    ctx.rotate(t * 0.15 * speed);
    ctx.strokeStyle = col + "70";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (let i = 0; i < 3; i++) {
      const a = (i / 3) * Math.PI * 2 - Math.PI / 2;
      const r = 34 * pulse;
      i === 0 ? ctx.moveTo(Math.cos(a) * r, Math.sin(a) * r)
              : ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r);
    }
    ctx.closePath(); ctx.stroke();
    ctx.restore();

    // three counter-rotating segmented rings
    ringSegments(108 * pulse, 10, 0.30,  t * 0.7 * speed, 5, col, 0.9);
    ringSegments(150 * pulse, 18, 0.45, -t * 0.45 * speed, 2.5, col, 0.55);
    ringSegments(196 * pulse,  6, 0.18,  t * 0.22 * speed, 1.5, col, 0.35);

    // orbiting tick marks on outer ring
    for (let i = 0; i < 36; i++) {
      const a = (i / 36) * Math.PI * 2 + t * 0.1 * speed;
      const r1 = 214 * pulse, r2 = (i % 6 === 0 ? 224 : 219) * pulse;
      ctx.strokeStyle = col + (i % 6 === 0 ? "80" : "35");
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(C + Math.cos(a) * r1, C + Math.sin(a) * r1);
      ctx.lineTo(C + Math.cos(a) * r2, C + Math.sin(a) * r2);
      ctx.stroke();
    }

    // thinking: comet sweep
    if (JVis.state === "thinking") {
      const a = t * 4;
      ctx.strokeStyle = col;
      ctx.lineWidth = 3;
      ctx.shadowColor = col; ctx.shadowBlur = 16;
      ctx.beginPath();
      ctx.arc(C, C, 150 * pulse, a, a + 0.7);
      ctx.stroke();
      ctx.shadowBlur = 0;
    }

    // amplitude decay so the orb relaxes smoothly
    JVis.amplitude *= 0.93;

    requestAnimationFrame(frame);
  }
  frame();
})();

/* ───────────────────────── waveform strip ───────────────────────── */
(() => {
  const cv = document.getElementById("waveform");
  const ctx = cv.getContext("2d");
  const W = cv.width, H = cv.height;
  const N = 64;
  const bars = new Array(N).fill(0);
  let t = 0;

  function frame() {
    t += 0.05;
    ctx.clearRect(0, 0, W, H);
    const col = JVis.color();
    const active = JVis.state === "speaking" || JVis.state === "listening";

    for (let i = 0; i < N; i++) {
      const target = active
        ? (Math.sin(t * 3 + i * 0.6) * 0.5 + 0.5) * (0.25 + JVis.amplitude * 1.6) *
          Math.exp(-Math.pow((i - N / 2) / (N / 2.4), 2))
        : 0.035 + Math.sin(t + i * 0.4) * 0.02;
      bars[i] += (target - bars[i]) * 0.25;

      const h = Math.max(2, bars[i] * H * 0.92);
      const x = (i + 0.5) * (W / N);
      ctx.strokeStyle = col + "cc";
      ctx.lineWidth = W / N * 0.45;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(x, H / 2 - h / 2);
      ctx.lineTo(x, H / 2 + h / 2);
      ctx.stroke();
    }
    requestAnimationFrame(frame);
  }
  frame();
})();
