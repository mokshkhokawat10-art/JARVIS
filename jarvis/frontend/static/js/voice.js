/* Voice engine — 100% free, no API key. Uses the browser Web Speech API:
     SpeechRecognition  → speech-to-text (+ wake-word gating)
     SpeechSynthesis    → text-to-speech (prefers a natural female voice)
   Also taps the mic with the Web Audio API to feed live amplitude to the orb,
   and supports barge-in (start talking to interrupt JARVIS).

   Exposes window.Voice with: start, stop, toggle, speak, stopSpeaking,
   onTranscript(cb), onState(cb), setWakeWords([...]).                        */
(() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;

  let recog = null, listening = false, wantsListening = false;
  let wakeWords = ['jarvis', 'hey jarvis'];
  let awake = false, awakeTimer = null;
  let transcriptCb = () => {}, stateCb = () => {};
  let audioCtx = null, analyser = null, micStream = null, levelRAF = null;

  const supported = !!SR;

  // ── Mic amplitude → orb waveform ──────────────────
  async function startMeter() {
    try {
      micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const src = audioCtx.createMediaStreamSource(micStream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteFrequencyData(data);
        let sum = 0;
        for (const v of data) sum += v;
        const lvl = Math.min(1, (sum / data.length) / 90);
        if (window.Orb && !speaking) window.Orb.setLevel(lvl);
        levelRAF = requestAnimationFrame(tick);
      };
      tick();
    } catch (e) { /* mic denied — STT may still work via recognition */ }
  }
  function stopMeter() {
    if (levelRAF) cancelAnimationFrame(levelRAF);
    if (micStream) micStream.getTracks().forEach(t => t.stop());
    if (audioCtx) audioCtx.close();
    micStream = audioCtx = analyser = null;
    if (window.Orb) window.Orb.setLevel(0);
  }

  // ── Recognition ───────────────────────────────────
  function build() {
    const r = new SR();
    r.continuous = true;
    r.interimResults = true;
    r.lang = 'en-US';

    r.onstart = () => { listening = true; stateCb('listening'); };
    r.onend = () => {
      listening = false;
      if (wantsListening) { try { r.start(); } catch (_) {} }  // auto-restart
      else stateCb('off');
    };
    r.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        wantsListening = false; stateCb('error');
      }
    };

    r.onresult = (ev) => {
      let interim = '', finalTxt = '';
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const txt = ev.results[i][0].transcript;
        if (ev.results[i].isFinal) finalTxt += txt; else interim += txt;
      }
      const heard = (finalTxt || interim).toLowerCase().trim();

      // Barge-in: speaking over JARVIS cancels its TTS.
      if (speaking && heard.length > 2) stopSpeaking();

      if (!finalTxt) return;
      const clean = finalTxt.toLowerCase().trim();
      const wake = wakeWords.find(w => clean.includes(w));

      if (awake) {
        clearTimeout(awakeTimer);
        awake = false;
        transcriptCb(finalTxt.trim());
      } else if (wake) {
        const after = clean.split(wake).slice(1).join(wake).trim();
        if (after.length > 1) {
          transcriptCb(finalTxt.trim());          // "jarvis open youtube"
        } else {
          awake = true;                            // bare "jarvis" → prompt
          speak('Yes?');
          stateCb('awake');
          awakeTimer = setTimeout(() => { awake = false; stateCb('listening'); }, 6000);
        }
      }
    };
    return r;
  }

  function start() {
    if (!supported) { stateCb('unsupported'); return; }
    wantsListening = true;
    if (!recog) recog = build();
    try { recog.start(); } catch (_) {}
    startMeter();
  }
  function stop() {
    wantsListening = false; awake = false;
    if (recog) try { recog.stop(); } catch (_) {}
    stopMeter();
    stateCb('off');
  }
  function toggle() { wantsListening ? stop() : start(); }

  // ── Synthesis (TTS) ───────────────────────────────
  let speaking = false, voice = null;

  function pickVoice() {
    const voices = synth.getVoices();
    const prefer = [
      /female/i, /samantha/i, /victoria/i, /serena/i, /zira/i,
      /aria/i, /jenny/i, /google uk english female/i, /google us english/i,
    ];
    for (const re of prefer) {
      const v = voices.find(x => /en/i.test(x.lang) && re.test(x.name));
      if (v) return v;
    }
    return voices.find(v => /en/i.test(v.lang)) || voices[0] || null;
  }
  if (synth) {
    voice = pickVoice();
    synth.onvoiceschanged = () => { voice = pickVoice(); };
  }

  function speak(text) {
    if (!synth || !text) return;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    if (voice) u.voice = voice;
    u.rate = 1.02; u.pitch = 1.0;
    let pulse = null;
    u.onstart = () => {
      speaking = true; stateCb('speaking');
      // animate orb while speaking (no live audio data from synth)
      pulse = setInterval(() => window.Orb && window.Orb.setLevel(0.3 + Math.random() * 0.4), 90);
    };
    u.onend = () => {
      speaking = false; clearInterval(pulse);
      if (window.Orb) window.Orb.setLevel(0);
      stateCb(wantsListening ? 'listening' : 'idle');
    };
    synth.speak(u);
  }
  function stopSpeaking() { if (synth) synth.cancel(); speaking = false; }

  window.Voice = {
    supported,
    start, stop, toggle, speak, stopSpeaking,
    isListening: () => wantsListening,
    isSpeaking: () => speaking,
    onTranscript: cb => (transcriptCb = cb),
    onState: cb => (stateCb = cb),
    setWakeWords: w => { if (Array.isArray(w) && w.length) wakeWords = w; },
  };
})();
