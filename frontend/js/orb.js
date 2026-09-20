/* orb.js — the reactor core. A state-driven, audio-reactive canvas
   renderer built for a matte, "physically engineered" read rather than
   a neon HUD: restrained glow, precision ring geometry, motivated light.

   States: idle · listening · thinking · speaking · executing · success · error
   API: const o = new Orb(canvas, {scale}); o.start(); o.setState('listening'); o.setLevel(0..1)
*/
(function (global) {
  'use strict';

  const STATES = {
    idle:      { color: [111, 214, 255], energy: 0.36, spin: 0.6 },
    listening: { color: [87, 217, 174],  energy: 0.72, spin: 1.1 },
    thinking:  { color: [224, 181, 99],  energy: 0.68, spin: 1.9 },
    speaking:  { color: [169, 233, 255], energy: 0.92, spin: 1.0 },
    executing: { color: [149, 153, 239], energy: 0.80, spin: 2.6 },
    success:   { color: [87, 207, 135],  energy: 1.00, spin: 1.4 },
    error:     { color: [240, 102, 90],  energy: 1.00, spin: 1.4 },
  };
  const PULSE_STATES = { success: true, error: true }; // momentary, auto-settle visually

  class Orb {
    constructor(canvas, opts = {}) {
      this.cv = canvas;
      this.c = canvas.getContext('2d');
      this.scale = opts.scale || 0.8;
      this.state = 'idle';
      this.cfg = STATES.idle;
      this.color = STATES.idle.color.slice();
      this.energy = STATES.idle.energy;
      this.level = 0;
      this.targetLevel = 0;
      this.running = false;
      this.stateEnteredAt = 0;
      this.tAccum = 0;

      this.particles = [];
      const n = opts.particles || 70;
      for (let i = 0; i < n; i++) {
        this.particles.push({
          a: Math.random() * Math.PI * 2,
          r: 0.58 + Math.random() * 0.62,
          s: (0.04 + Math.random() * 0.16) * (Math.random() < 0.5 ? -1 : 1),
          z: Math.random(),
        });
      }
      this._resize = this._resize.bind(this);
      window.addEventListener('resize', this._resize);
      this._resize();
    }

    _resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const r = this.cv.getBoundingClientRect();
      this.cv.width = Math.max(1, r.width * dpr);
      this.cv.height = Math.max(1, r.height * dpr);
      this.c.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.w = r.width;
      this.h = r.height;
    }

    setState(s) {
      if (STATES[s] && s !== this.state) {
        this.state = s;
        this.cfg = STATES[s];
        this.stateEnteredAt = this.tAccum;
      }
    }
    setLevel(v) { this.targetLevel = Math.max(0, Math.min(1, v || 0)); }

    start() {
      if (this.running) return;
      this.running = true;
      let last = null;
      const loop = (ts) => {
        if (!this.running) return;
        const s = ts / 1000;
        if (last == null) last = s;
        this.tAccum += Math.min(0.05, s - last);
        last = s;
        this._frame(this.tAccum);
        requestAnimationFrame(loop);
      };
      requestAnimationFrame(loop);
    }
    stop() { this.running = false; }

    _frame(t) {
      const c = this.c, w = this.w, h = this.h;
      if (!w || !h) { this._resize(); return; }

      this.level += (this.targetLevel - this.level) * 0.16;
      const tgt = this.cfg;
      for (let i = 0; i < 3; i++) this.color[i] += (tgt.color[i] - this.color[i]) * 0.07;
      this.energy += (tgt.energy - this.energy) * 0.07;

      const [r, g, b] = this.color.map(Math.round);
      const col = (a) => `rgba(${r},${g},${b},${a})`;
      const R = Math.min(w, h) * 0.5 * this.scale;
      const E = this.energy, L = this.level;
      const age = t - this.stateEnteredAt; // seconds since entering current state

      c.clearRect(0, 0, w, h);
      c.save();
      c.translate(w / 2, h / 2 - h * 0.015);

      // ── volumetric halo — restrained, motivated by state energy only ──
      const halo = c.createRadialGradient(0, 0, 0, 0, 0, R * 1.3);
      halo.addColorStop(0, col(0.05 + 0.05 * E + 0.05 * L));
      halo.addColorStop(0.55, col(0.02 * E));
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = halo;
      c.beginPath(); c.arc(0, 0, R * 1.3, 0, 7); c.fill();

      c.globalCompositeOperation = 'lighter';

      // ── orbital particles — fine, precise, not a starfield ──
      for (const p of this.particles) {
        p.a += p.s * 0.014 * (0.5 + E) * this.cfg.spin * 0.6;
        const rr = R * p.r * (1 + Math.sin(t * 0.6 + p.z * 6) * 0.02);
        const x = Math.cos(p.a) * rr, y = Math.sin(p.a) * rr;
        const s = 0.7 + p.z * 1.1;
        c.fillStyle = col(0.14 + 0.26 * E * p.z);
        c.fillRect(x - s / 2, y - s / 2, s, s);
      }

      // ── precision tick ring ──
      const ticks = 60, rT = R * 0.90;
      c.lineWidth = 1;
      for (let i = 0; i < ticks; i++) {
        const a = (i / ticks) * Math.PI * 2 + t * 0.08 * this.cfg.spin;
        const major = i % 5 === 0;
        const hl = (Math.sin(a * 3 - t * 1.6) + 1) / 2;
        c.strokeStyle = col((major ? 0.16 : 0.08) + hl * 0.18 * E);
        const len = major ? 6 : 3;
        c.beginPath();
        c.moveTo(Math.cos(a) * rT, Math.sin(a) * rT);
        c.lineTo(Math.cos(a) * (rT + len), Math.sin(a) * (rT + len));
        c.stroke();
      }

      // ── concentric engineered rings (thin, precise, low glow) ──
      const rings = [
        { r: 0.60, w: 1.6, d: [R * 0.34, R * 0.20], sp: 0.32 },
        { r: 0.70, w: 1.1, d: [R * 0.10, R * 0.08], sp: -0.5 },
        { r: 0.97, w: 1,   d: [R * 0.6, R * 0.5],  sp: 0.14 },
      ];
      for (const ring of rings) {
        c.save();
        c.rotate(t * ring.sp * this.cfg.spin);
        c.strokeStyle = col(0.22 + 0.16 * E);
        c.lineWidth = ring.w;
        c.setLineDash(ring.d);
        c.shadowColor = col(0.6);
        c.shadowBlur = 4;
        c.beginPath(); c.arc(0, 0, R * ring.r, 0, Math.PI * 2); c.stroke();
        c.restore();
      }
      c.setLineDash([]);
      c.shadowBlur = 0;

      // ── state-specific mechanism ──
      if (this.state === 'thinking') {
        this._sweep(c, R, t, col, 3.0, 0.55);
      } else if (this.state === 'executing') {
        this._segmentedRing(c, R, t, col);
      } else if (this.state === 'listening') {
        // a slow outward ring keyed to real mic level
        const pr = R * (0.78 + 0.22 * L);
        c.strokeStyle = col(0.10 + 0.22 * L);
        c.lineWidth = 1.4;
        c.beginPath(); c.arc(0, 0, pr, 0, Math.PI * 2); c.stroke();
      } else if (PULSE_STATES[this.state]) {
        this._settlePulse(c, R, age, col);
      }

      // ── radial waveform — real for listening, synthetic for speaking ──
      const bars = 72, rW = R * 0.48;
      c.lineWidth = 1.8;
      c.lineCap = 'round';
      for (let i = 0; i < bars; i++) {
        const a = (i / bars) * Math.PI * 2;
        const n = Math.abs(Math.sin(i * 0.7 + t * 2.1)) * 0.55 +
                  Math.abs(Math.sin(i * 1.9 - t * 3.1)) * 0.45;
        const amp = (0.04 + 0.20 * L + 0.03 * E) * R * n + 1.5;
        c.strokeStyle = col(0.14 + 0.5 * (0.3 + 0.7 * L) * n);
        c.beginPath();
        c.moveTo(Math.cos(a) * rW, Math.sin(a) * rW);
        c.lineTo(Math.cos(a) * (rW + amp), Math.sin(a) * (rW + amp));
        c.stroke();
      }

      // ── reactor core: containment ring + plasma ──
      const pulse = 1 + 0.04 * Math.sin(t * 2.0) + L * 0.18;
      const rc = R * 0.27 * pulse;
      const core = c.createRadialGradient(0, 0, 0, 0, 0, rc);
      core.addColorStop(0, `rgba(255,255,255,${0.7 + 0.2 * L})`);
      core.addColorStop(0.3, col(0.85));
      core.addColorStop(0.75, col(0.28));
      core.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = core;
      c.beginPath(); c.arc(0, 0, rc, 0, 7); c.fill();

      c.globalCompositeOperation = 'source-over';
      c.strokeStyle = col(0.85);
      c.lineWidth = 1.4;
      c.shadowColor = col(0.9);
      c.shadowBlur = 8;
      c.beginPath(); c.arc(0, 0, R * 0.31 * pulse, 0, 7); c.stroke();
      // matte containment bezel just outside the plasma
      c.shadowBlur = 0;
      c.strokeStyle = col(0.3);
      c.lineWidth = 3;
      c.beginPath(); c.arc(0, 0, R * 0.36, 0, 7); c.stroke();

      c.restore();
    }

    // rotating scan wedge — used while thinking
    _sweep(c, R, t, col, speed, alpha) {
      c.save();
      c.rotate(t * speed);
      const sweep = c.createRadialGradient(0, 0, R * 0.25, 0, 0, R);
      sweep.addColorStop(0, 'rgba(0,0,0,0)');
      sweep.addColorStop(1, col(alpha * 0.4));
      c.fillStyle = sweep;
      c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, 0, 0.5); c.closePath(); c.fill();
      c.restore();
    }

    // segmented ring lighting up sequentially — a "mechanism at work" cue
    _segmentedRing(c, R, t, col) {
      const segs = 16, rS = R * 0.80;
      const active = Math.floor((t * 6) % segs);
      c.lineCap = 'butt';
      for (let i = 0; i < segs; i++) {
        const a0 = (i / segs) * Math.PI * 2;
        const a1 = a0 + (Math.PI * 2 / segs) * 0.62;
        const dist = Math.min((i - active + segs) % segs, (active - i + segs) % segs);
        const glow = Math.max(0, 1 - dist / 4);
        c.strokeStyle = col(0.10 + 0.55 * glow);
        c.lineWidth = 2.4;
        c.beginPath(); c.arc(0, 0, rS, a0, a1); c.stroke();
      }
    }

    // success/error: one brief outward confirmation ring, then it's spent
    _settlePulse(c, R, age, col) {
      const dur = 0.9;
      if (age > dur) return;
      const k = age / dur;
      const pr = R * (0.5 + k * 0.7);
      c.strokeStyle = col((1 - k) * 0.5);
      c.lineWidth = 2 - k * 1.4;
      c.beginPath(); c.arc(0, 0, pr, 0, Math.PI * 2); c.stroke();
    }
  }

  global.Orb = Orb;
})(window);
