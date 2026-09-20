/* orb.js — the arc-reactor. A state-driven, audio-reactive canvas renderer.
   States: idle · listening · thinking · speaking
   API:    const o = new Orb(canvas, {scale}); o.start(); o.setState('listening'); o.setLevel(0..1)
*/
(function (global) {
  'use strict';

  const STATES = {
    idle:      { color: [53, 224, 255],  energy: 0.45, spin: 1.0 },
    listening: { color: [77, 255, 195],  energy: 0.85, spin: 1.6 },
    thinking:  { color: [255, 195, 92],  energy: 0.70, spin: 2.8 },
    speaking:  { color: [143, 240, 255], energy: 1.00, spin: 1.3 },
  };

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
      this.particles = [];
      const n = opts.particles || 110;
      for (let i = 0; i < n; i++) {
        this.particles.push({
          a: Math.random() * Math.PI * 2,
          r: 0.55 + Math.random() * 0.8,
          s: (0.05 + Math.random() * 0.28) * (Math.random() < 0.5 ? -1 : 1),
          z: Math.random(),
          tw: Math.random() * Math.PI * 2,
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

    setState(s) { if (STATES[s]) { this.state = s; this.cfg = STATES[s]; } }
    setLevel(v) { this.targetLevel = Math.max(0, Math.min(1, v || 0)); }

    start() {
      if (this.running) return;
      this.running = true;
      const loop = (ts) => {
        if (!this.running) return;
        this._frame(ts / 1000);
        requestAnimationFrame(loop);
      };
      requestAnimationFrame(loop);
    }
    stop() { this.running = false; }

    _frame(t) {
      const c = this.c, w = this.w, h = this.h;
      if (!w || !h) { this._resize(); return; }

      // easing toward targets
      this.level += (this.targetLevel - this.level) * 0.18;
      const tgt = this.cfg;
      for (let i = 0; i < 3; i++) this.color[i] += (tgt.color[i] - this.color[i]) * 0.06;
      this.energy += (tgt.energy - this.energy) * 0.06;

      const [r, g, b] = this.color.map(Math.round);
      const col = (a) => `rgba(${r},${g},${b},${a})`;
      const R = Math.min(w, h) * 0.5 * this.scale;
      const E = this.energy, L = this.level;

      c.clearRect(0, 0, w, h);
      c.save();
      c.translate(w / 2, h / 2 - h * 0.02);
      c.globalCompositeOperation = 'lighter';

      // ambient halo
      const halo = c.createRadialGradient(0, 0, 0, 0, 0, R * 1.28);
      halo.addColorStop(0, col(0.10 * E + 0.10 * L));
      halo.addColorStop(0.5, col(0.045 * E));
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = halo;
      c.beginPath(); c.arc(0, 0, R * 1.28, 0, 7); c.fill();

      // orbiting particle field
      for (const p of this.particles) {
        p.a += p.s * 0.016 * (0.6 + E) * this.cfg.spin * 0.6;
        const rr = R * p.r * (1 + Math.sin(t * 0.8 + p.tw) * 0.03 + L * 0.12 * p.z);
        const x = Math.cos(p.a) * rr, y = Math.sin(p.a) * rr;
        const s = 0.8 + p.z * 1.9;
        const tw = 0.25 + 0.55 * Math.abs(Math.sin(t * 1.5 + p.tw));
        c.fillStyle = col(tw * (0.22 + 0.5 * E));
        c.fillRect(x - s / 2, y - s / 2, s, s);
      }

      // tick ring
      const ticks = 72, rT = R * 0.86;
      c.lineWidth = 1;
      for (let i = 0; i < ticks; i++) {
        const a = (i / ticks) * Math.PI * 2 + t * 0.15 * this.cfg.spin;
        const hl = (Math.sin(a * 3 - t * 2.2) + 1) / 2;
        c.strokeStyle = col(0.10 + hl * 0.30 * E);
        c.beginPath();
        c.moveTo(Math.cos(a) * rT, Math.sin(a) * rT);
        c.lineTo(Math.cos(a) * (rT + 3 + hl * 5), Math.sin(a) * (rT + 3 + hl * 5));
        c.stroke();
      }

      // rotating dashed arc rings
      const rings = [
        { r: 0.62, w: 2.4, d: [R * 0.50, R * 0.28], sp: 0.5 },
        { r: 0.72, w: 1.6, d: [R * 0.16, R * 0.10], sp: -0.85 },
        { r: 0.96, w: 1.1, d: [R * 0.75, R * 0.42], sp: 0.25 },
      ];
      for (const ring of rings) {
        c.save();
        c.rotate(t * ring.sp * this.cfg.spin);
        c.strokeStyle = col(0.32 + 0.25 * E);
        c.lineWidth = ring.w;
        c.setLineDash(ring.d);
        c.shadowColor = col(0.8);
        c.shadowBlur = 8;
        c.beginPath(); c.arc(0, 0, R * ring.r, 0, Math.PI * 2); c.stroke();
        c.restore();
      }
      c.setLineDash([]);
      c.shadowBlur = 0;

      // radial waveform — the voice
      const bars = 96, rW = R * 0.50;
      c.lineWidth = 2;
      c.lineCap = 'round';
      for (let i = 0; i < bars; i++) {
        const a = (i / bars) * Math.PI * 2;
        const n = Math.abs(Math.sin(i * 0.7 + t * 2.4)) * 0.55 +
                  Math.abs(Math.sin(i * 1.9 - t * 3.6)) * 0.45;
        const amp = (0.05 + 0.24 * L + 0.04 * E) * R * n + 2;
        c.strokeStyle = col(0.22 + 0.6 * (0.3 + 0.7 * L) * n);
        c.beginPath();
        c.moveTo(Math.cos(a) * rW, Math.sin(a) * rW);
        c.lineTo(Math.cos(a) * (rW + amp), Math.sin(a) * (rW + amp));
        c.stroke();
      }

      // radar sweep while thinking
      if (this.state === 'thinking') {
        c.save();
        c.rotate(t * 3.2);
        const sweep = c.createRadialGradient(0, 0, R * 0.3, 0, 0, R);
        sweep.addColorStop(0, 'rgba(0,0,0,0)');
        sweep.addColorStop(1, col(0.26));
        c.fillStyle = sweep;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, 0, 0.7); c.closePath(); c.fill();
        c.restore();
      }

      // reactor core
      const pulse = 1 + 0.05 * Math.sin(t * 2.2) + L * 0.22;
      const rc = R * 0.30 * pulse;
      const core = c.createRadialGradient(0, 0, 0, 0, 0, rc);
      core.addColorStop(0, `rgba(255,255,255,${0.85 + 0.15 * L})`);
      core.addColorStop(0.25, col(0.9));
      core.addColorStop(0.7, col(0.35));
      core.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = core;
      c.beginPath(); c.arc(0, 0, rc, 0, 7); c.fill();

      c.strokeStyle = col(0.9);
      c.lineWidth = 2;
      c.shadowColor = col(1);
      c.shadowBlur = 14;
      c.beginPath(); c.arc(0, 0, R * 0.34 * pulse, 0, 7); c.stroke();
      c.shadowBlur = 0;

      c.restore();
    }
  }

  global.Orb = Orb;
})(window);
