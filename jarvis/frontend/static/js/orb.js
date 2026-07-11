/* Arc-reactor orb. Exposes window.Orb with:
     Orb.setState('idle'|'listening'|'thinking'|'speaking'|'alert')
     Orb.setLevel(0..1)   // live audio amplitude, drives the waveform ring
   Pure canvas, no dependencies. Respects prefers-reduced-motion.            */
(() => {
  const canvas = document.getElementById('orb');
  const ctx = canvas.getContext('2d');
  const DPR = Math.min(window.devicePixelRatio || 1, 2);
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function size() {
    const css = canvas.getBoundingClientRect();
    canvas.width = css.width * DPR;
    canvas.height = css.height * DPR;
  }
  size();
  window.addEventListener('resize', size);

  const STATES = {
    idle:      { color: [63, 231, 255], spin: 0.2, pulse: 0.05, ringGap: 0 },
    listening: { color: [63, 231, 255], spin: 0.5, pulse: 0.14, ringGap: 0 },
    thinking:  { color: [120, 180, 255], spin: 1.4, pulse: 0.08, ringGap: 8 },
    speaking:  { color: [84, 245, 176], spin: 0.6, pulse: 0.10, ringGap: 0 },
    alert:     { color: [255, 179, 71], spin: 0.8, pulse: 0.18, ringGap: 4 },
  };

  let state = 'idle';
  let level = 0;       // target amplitude
  let smooth = 0;      // smoothed amplitude
  let cur = STATES.idle.color.slice();
  let t = 0;

  const lerp = (a, b, n) => a + (b - a) * n;
  const particles = Array.from({ length: 70 }, () => ({
    a: Math.random() * Math.PI * 2,
    r: 0.55 + Math.random() * 0.4,
    s: 0.2 + Math.random() * 0.8,
  }));

  function draw() {
    const W = canvas.width, H = canvas.height;
    const cx = W / 2, cy = H / 2;
    const R = Math.min(W, H) * 0.32;
    const cfg = STATES[state];

    // ease colour toward target
    for (let i = 0; i < 3; i++) cur[i] = lerp(cur[i], cfg.color[i], 0.08);
    const C = (a = 1) => `rgba(${cur[0]|0},${cur[1]|0},${cur[2]|0},${a})`;
    smooth = lerp(smooth, level, 0.25);

    ctx.clearRect(0, 0, W, H);
    t += reduce ? 0.004 : 0.016;
    const breathe = 1 + Math.sin(t * 2) * cfg.pulse;

    // particle field
    particles.forEach(p => {
      p.a += 0.002 * p.s * (state === 'listening' ? -2 : 1);
      const pr = R * (1.5 + p.r) * (state === 'listening' ? 1 - smooth * 0.2 : 1);
      const x = cx + Math.cos(p.a) * pr, y = cy + Math.sin(p.a) * pr;
      ctx.fillStyle = C(0.12 + p.s * 0.12);
      ctx.beginPath(); ctx.arc(x, y, DPR * 1.4, 0, Math.PI * 2); ctx.fill();
    });

    // rotating outer rings
    for (let i = 0; i < 3; i++) {
      const rr = R * (1.18 + i * 0.16) * breathe;
      const seg = state === 'thinking' ? cfg.ringGap : 0;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(t * cfg.spin * (i % 2 ? -1 : 1));
      ctx.strokeStyle = C(0.35 - i * 0.08);
      ctx.lineWidth = DPR * (i === 0 ? 2 : 1);
      if (seg) ctx.setLineDash([rr * 0.5, rr * 0.18]);
      ctx.beginPath(); ctx.arc(0, 0, rr, 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      // tick marks
      if (i === 1) {
        for (let k = 0; k < 36; k++) {
          const a = (k / 36) * Math.PI * 2;
          const r1 = rr * 1.02, r2 = rr * (1.06 + (k % 9 === 0 ? 0.04 : 0));
          ctx.strokeStyle = C(k % 9 === 0 ? 0.5 : 0.18);
          ctx.beginPath();
          ctx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
          ctx.lineTo(Math.cos(a) * r2, Math.sin(a) * r2);
          ctx.stroke();
        }
      }
      ctx.restore();
    }

    // waveform ring (audio reactive)
    const pts = 96;
    ctx.beginPath();
    for (let i = 0; i <= pts; i++) {
      const a = (i / pts) * Math.PI * 2;
      const wob = Math.sin(a * 6 + t * 6) * smooth * R * 0.5
                + Math.sin(a * 13 - t * 4) * smooth * R * 0.25;
      const rr = R * breathe + wob;
      const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.strokeStyle = C(0.9);
    ctx.lineWidth = DPR * 2;
    ctx.shadowBlur = 24 * DPR; ctx.shadowColor = C(0.9);
    ctx.stroke();
    ctx.shadowBlur = 0;

    // glowing core
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * breathe);
    g.addColorStop(0, `rgba(214,251,255,${0.85})`);
    g.addColorStop(0.3, C(0.5));
    g.addColorStop(1, C(0));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(cx, cy, R * breathe, 0, Math.PI * 2); ctx.fill();

    // triangular reactor core
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(t * 0.3);
    ctx.strokeStyle = `rgba(255,255,255,0.85)`;
    ctx.lineWidth = DPR * 1.5;
    ctx.beginPath();
    for (let i = 0; i < 3; i++) {
      const a = (i / 3) * Math.PI * 2 - Math.PI / 2;
      const x = Math.cos(a) * R * 0.34, y = Math.sin(a) * R * 0.34;
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    }
    ctx.closePath(); ctx.stroke();
    ctx.restore();

    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);

  window.Orb = {
    setState: s => { if (STATES[s]) state = s; },
    setLevel: v => { level = Math.max(0, Math.min(1, v)); },
  };
})();
