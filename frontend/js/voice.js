/* voice.js — the voice of JARVIS.
   · Wake-word + continuous speech recognition (Web Speech API, Chrome/Edge)
   · Natural TTS: auto-picks the best neural voice installed (Edge "Natural"
     voices, Google voices) and streams speech sentence-by-sentence, so JARVIS
     starts talking the moment the first sentence arrives — like GPT/Claude voice.
   · Barge-in: talk over JARVIS and it stops and listens.
   · Conversation window: after it answers, follow up for a few seconds
     without repeating the wake word.
*/
(function (global) {
  'use strict';

  const SR = global.SpeechRecognition || global.webkitSpeechRecognition;

  class VoiceEngine {
    constructor() {
      this.supported = !!SR;
      this.ttsAvailable = 'speechSynthesis' in global;
      this.wakeWords = ['jarvis', 'hey jarvis'];
      this.enabled = false;          // mic armed
      this.alwaysOn = false;         // voice-mode: every utterance is a command
      this.conversationUntil = 0;    // follow-ups allowed until this timestamp
      this.awaitingCommand = false;  // bare wake word heard, waiting for the ask
      this.micState = this.supported ? 'off' : 'unsupported';

      // TTS internals
      this.voice = null;
      this.queue = [];
      this.pendingText = '';
      this.streamOpen = false;
      this.speaking = false;
      this._uttering = false;
      this.spokenBuffer = '';
      this.lastSpeakEndAt = 0;

      // callbacks (wired by app.js)
      this.onWake = () => {};
      this.onCommand = () => {};
      this.onInterim = () => {};
      this.onLevel = () => {};
      this.onSpeakStart = () => {};
      this.onSpeakEnd = () => {};
      this.onMicState = () => {};
      this.onWakeTimeout = () => {};

      if (this.ttsAvailable) {
        const load = () => { this.voice = this._pickVoice(); };
        load();
        try { global.speechSynthesis.addEventListener('voiceschanged', load); } catch (_) {}
      }
    }

    configure(opts) {
      if (opts && Array.isArray(opts.wakeWords) && opts.wakeWords.length) {
        this.wakeWords = opts.wakeWords.map((w) => String(w).toLowerCase().trim()).filter(Boolean);
        this.wakeWords.sort((a, b) => b.length - a.length); // match "hey jarvis" before "jarvis"
      }
    }

    /* ── microphone / recognition ──────────────────────── */
    async enable() {
      // Re-entrancy guard: a rapid double-click (or a click landing while
      // the native permission prompt is still pending) must not spin up a
      // second getUserMedia stream / SpeechRecognition instance.
      if (this.enabled) return true;
      if (this._enabling) return this._enabling;
      this._enabling = (async () => {
        if (!this.supported) { this._mic('unsupported'); return false; }
        try {
          await this._startMeter();
        } catch (err) {
          // NotFoundError/OverconstrainedError: no microphone hardware at
          // all — a different situation from the user declining the
          // permission prompt (NotAllowedError/SecurityError), so it gets
          // its own state and message rather than a misleading "blocked".
          const noDevice = err && (err.name === 'NotFoundError' || err.name === 'OverconstrainedError');
          this._mic(noDevice ? 'no-device' : 'blocked');
          return false;
        }
        this.enabled = true;
        this._startRecognition();
        this._mic('live');
        return true;
      })();
      try {
        return await this._enabling;
      } finally {
        this._enabling = null;
      }
    }

    disable() {
      this.enabled = false;
      this.alwaysOn = false;
      this.awaitingCommand = false;
      if (this._awaitTimer) clearTimeout(this._awaitTimer);
      try { this.rec && this.rec.stop(); } catch (_) {}
      this._stopMeter();
      this._mic('off');
    }

    setAlwaysOn(v) { this.alwaysOn = !!v; }
    openConversationWindow(ms = 8000) { this.conversationUntil = Date.now() + ms; }

    _mic(s) { this.micState = s; this.onMicState(s); }

    _startRecognition() {
      if (!this.enabled) return;
      const rec = new SR();
      rec.lang = 'en-US';
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      rec.onresult = (e) => {
        let interim = '';
        const finals = [];
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const res = e.results[i];
          if (res.isFinal) finals.push(res[0].transcript);
          else interim += res[0].transcript;
        }
        if (interim) this._handleInterim(interim);
        for (const f of finals) this._handleFinal(f);
      };
      rec.onerror = (e) => {
        if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
          this.enabled = false;
          this._mic('blocked');
        } else if (e.error === 'audio-capture') {
          // Recognition itself found no capturable audio device — the mic
          // was likely unplugged or disabled after we started listening.
          this.enabled = false;
          this._stopMeter();
          this._mic('no-device');
        }
        // Other transient errors ('network', 'no-speech', 'aborted') are
        // expected in normal use and handled by onend's quiet rearm below.
      };
      rec.onend = () => {
        // Chrome halts recognition after silence — quietly rearm.
        if (this.enabled) setTimeout(() => this._startRecognition(), 250);
      };
      try { rec.start(); } catch (_) {}
      this.rec = rec;
    }

    _norm(s) {
      return String(s).toLowerCase()
        .replace(/[^a-z0-9\s']/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
    }

    _isEcho(norm) {
      // Ignore the TTS voice leaking back into the mic.
      if (!this.speaking && Date.now() - this.lastSpeakEndAt > 1500) return false;
      const buf = this._norm(this.spokenBuffer);
      if (!buf) return false;
      if (buf.includes(norm)) return true;
      const words = norm.split(' ').filter((w) => w.length > 2);
      if (!words.length) return true;
      const hits = words.filter((w) => buf.includes(w)).length;
      return hits / words.length > 0.7;
    }

    _findWake(norm) {
      let best = null;
      for (const w of this.wakeWords) {
        const idx = norm.indexOf(w);
        if (idx !== -1 && (best === null || idx < best.idx)) best = { idx, end: idx + w.length };
      }
      return best;
    }

    _stripFillers(s) {
      return s.replace(/^[,.\s]+/, '')
              .replace(/^(please|can you|could you|would you)\s+/, '')
              .trim();
    }

    _handleInterim(raw) {
      this.onInterim(raw);
      if (this.speaking) {
        const norm = this._norm(raw);
        if (norm.split(' ').length >= 3 && !this._isEcho(norm)) this.cancelSpeech(); // barge-in
      }
    }

    _handleFinal(raw) {
      const norm = this._norm(raw);
      if (!norm) return;
      if (this._isEcho(norm)) return;

      if (this.speaking) this.cancelSpeech(); // barge-in on final too

      const wake = this._findWake(norm);
      if (wake) {
        if (this._awaitTimer) clearTimeout(this._awaitTimer);
        this.awaitingCommand = false;
        const rest = this._stripFillers(norm.slice(wake.end));
        if (rest.length >= 2) {
          this.onCommand(rest);               // "jarvis open youtube" — one breath
        } else {
          this.awaitingCommand = true;        // bare "jarvis" → "Yes?"
          this.onWake();
          this._awaitTimer = setTimeout(() => {
            this.awaitingCommand = false;
            this.onWakeTimeout();
          }, 7000);
        }
        return;
      }

      if (this.awaitingCommand) {
        if (this._awaitTimer) clearTimeout(this._awaitTimer);
        this.awaitingCommand = false;
        this.onCommand(this._stripFillers(norm));
        return;
      }

      if (this.alwaysOn || Date.now() < this.conversationUntil) {
        this.conversationUntil = 0;
        this.onCommand(this._stripFillers(norm));
        return;
      }
      // ambient speech without a wake word → discarded
    }

    /* ── mic level meter (drives the orb) ─────────────── */
    async _startMeter() {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      // The OS/browser can end the track on its own (device unplugged,
      // revoked in the OS privacy panel, another app took exclusive
      // access) without ever calling our disable() — without this we'd
      // sit there silently "listening" with a dead stream.
      this.stream.getAudioTracks().forEach((track) => {
        track.addEventListener('ended', () => {
          if (!this.enabled) return;
          this.disable();
          this._mic('no-device');
        });
      });
      const AC = global.AudioContext || global.webkitAudioContext;
      this.actx = new AC();
      const src = this.actx.createMediaStreamSource(this.stream);
      this.analyser = this.actx.createAnalyser();
      this.analyser.fftSize = 512;
      src.connect(this.analyser);
      this._meterBuf = new Uint8Array(this.analyser.fftSize);
      const tick = () => {
        if (!this.enabled || !this.analyser) return;
        this.analyser.getByteTimeDomainData(this._meterBuf);
        let sum = 0;
        for (let i = 0; i < this._meterBuf.length; i++) {
          const v = (this._meterBuf[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / this._meterBuf.length);
        this.onLevel(Math.min(1, rms * 4.5));
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }

    _stopMeter() {
      try { this.stream && this.stream.getTracks().forEach((t) => t.stop()); } catch (_) {}
      try { this.actx && this.actx.close(); } catch (_) {}
      this.stream = this.actx = this.analyser = null;
    }

    /* ── text-to-speech ───────────────────────────────── */
    _pickVoice() {
      const vs = global.speechSynthesis.getVoices();
      if (!vs.length) return null;
      const prefs = [
        /Google UK English Female/i,
        /Microsoft (Sonia|Libby|Aria|Jenny|Emma|Ava|Michelle).*(Natural|Online)/i,
        /Online.*Natural.*English/i,
        /Google (US|UK) English/i,
        /Microsoft (Hazel|Susan|Zira)/i,
        /Samantha|Karen|Moira/i,
      ];
      for (const p of prefs) {
        const v = vs.find((v) => p.test(v.name));
        if (v) return v;
      }
      return vs.find((v) => /^en[-_]/i.test(v.lang || '')) || vs[0];
    }

    _clean(text) {
      return String(text)
        .replace(/```[\s\S]*?```/g, ' code block omitted ')
        .replace(/[*_`#>~|]/g, '')
        .replace(/\s+/g, ' ')
        .trim();
    }

    beginStream() { this.streamOpen = true; }

    feedToken(tok) {
      this.pendingText += tok;
      this._drainSentences();
    }

    endStream() {
      this.streamOpen = false;
      this._flushPending();
      this._maybeFinish();
    }

    speak(text) {
      const t = this._clean(text);
      if (!t) return;
      this.pendingText += t + ' ';
      this._drainSentences();
      this._flushPending();
    }

    _drainSentences() {
      // Pull out every complete sentence and speak it immediately.
      for (;;) {
        const m = this.pendingText.match(/([\s\S]*?(?:[.!?…]["')\]]*(?=\s)|\n))([\s\S]*)/);
        if (!m) break;
        const sent = m[1].trim();
        this.pendingText = m[2].replace(/^\s+/, '');
        if (sent) this._enqueue(sent);
      }
      // Guard: very long clause with no punctuation — split at a natural gap.
      if (this.pendingText.length > 260) {
        const cut = this.pendingText.lastIndexOf(' ', 240);
        if (cut > 60) {
          this._enqueue(this.pendingText.slice(0, cut).trim());
          this.pendingText = this.pendingText.slice(cut + 1);
        }
      }
    }

    _flushPending() {
      const rest = this.pendingText.trim();
      this.pendingText = '';
      if (rest) this._enqueue(rest);
    }

    _enqueue(sentence) {
      const t = this._clean(sentence);
      if (!t || !this.ttsAvailable) return;
      this.queue.push(t);
      this._drainQueue();
    }

    _drainQueue() {
      if (this._uttering || !this.queue.length) return;
      const text = this.queue.shift();
      const u = new SpeechSynthesisUtterance(text);
      if (this.voice) u.voice = this.voice;
      u.rate = 1.04;
      u.pitch = 1.0;
      u.volume = 1;
      u.onstart = () => {
        if (!this.speaking) { this.speaking = true; this.onSpeakStart(); }
        this.spokenBuffer = (this.spokenBuffer + ' ' + text).slice(-700);
      };
      const settle = () => {
        this._uttering = false;
        this._maybeFinish();
        this._drainQueue();
      };
      u.onend = settle;
      u.onerror = settle;
      this._uttering = true;
      try { global.speechSynthesis.speak(u); } catch (_) { settle(); }
    }

    _maybeFinish() {
      if (this.speaking && !this._uttering && !this.queue.length &&
          !this.pendingText && !this.streamOpen) {
        this.speaking = false;
        this.lastSpeakEndAt = Date.now();
        this.onSpeakEnd();
      }
    }

    cancelSpeech() {
      this.queue = [];
      this.pendingText = '';
      this.streamOpen = false;
      this._uttering = false;
      try { global.speechSynthesis.cancel(); } catch (_) {}
      if (this.speaking) {
        this.speaking = false;
        this.lastSpeakEndAt = Date.now();
        this.onSpeakEnd();
      }
    }
  }

  global.VoiceEngine = VoiceEngine;
})(window);
