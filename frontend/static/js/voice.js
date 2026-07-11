/* ════════════════════════════════════════════════════════════════════
   voice.js — the voice engine
   - Continuous speech recognition (Web Speech API, Chrome/Edge)
   - Wake word detection ("jarvis", "hey jarvis" — served by the backend)
   - Natural female TTS via speechSynthesis, sentence-streamed
   - Interruptible: speaking stops the moment you talk or press Esc
   - Voice activity → JVis.amplitude for the orb/waveform
   ════════════════════════════════════════════════════════════════════ */

window.JVoice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;

  let recognition = null;
  let enabled = false;          // mic toggle
  let awake = false;            // wake word heard, capturing a command
  let awakeTimer = null;
  let wakeWords = ["jarvis", "hey jarvis"];
  let voice = null;             // chosen TTS voice
  let speakQueue = [];
  let speaking = false;
  let onCommand = null;         // callback(text)
  let onState = null;           // callback("standby"|"listening"|"awake")

  const supported = !!SR && !!synth;

  /* ---------- voice selection: prefer natural female English ---------- */
  function pickVoice() {
    const voices = synth.getVoices();
    if (!voices.length) return;
    const prefs = [
      v => /en/i.test(v.lang) && /female|zira|aria|jenny|samantha|karen|serena|google uk english female/i.test(v.name),
      v => /en/i.test(v.lang) && /google/i.test(v.name),
      v => /en/i.test(v.lang),
    ];
    for (const test of prefs) {
      const found = voices.find(test);
      if (found) { voice = found; return; }
    }
    voice = voices[0];
  }
  if (synth) {
    pickVoice();
    synth.onvoiceschanged = pickVoice;
  }

  /* ---------- text-to-speech, sentence-buffered & interruptible ---------- */
  function speakSentence(text) {
    const clean = text.replace(/[*_#`>~]/g, "").trim();
    if (!clean) return;
    speakQueue.push(clean);
    drainQueue();
  }

  function drainQueue() {
    if (speaking || !speakQueue.length || !synth) return;
    speaking = true;
    const u = new SpeechSynthesisUtterance(speakQueue.shift());
    if (voice) u.voice = voice;
    u.rate = 1.04; u.pitch = 1.06; u.volume = 1;
    u.onstart = () => { JVis.state = "speaking"; };
    u.onboundary = () => { JVis.amplitude = Math.min(1, JVis.amplitude + 0.5); };
    u.onend = () => {
      speaking = false;
      if (!speakQueue.length) JVis.state = enabled ? "listening" : "idle";
      drainQueue();
    };
    u.onerror = u.onend;
    synth.speak(u);
  }

  function stopSpeaking() {
    speakQueue = [];
    speaking = false;
    if (synth) synth.cancel();
    if (JVis.state === "speaking") JVis.state = enabled ? "listening" : "idle";
  }

  /* ---------- recognition: continuous + wake word ---------- */
  function buildRecognition() {
    const r = new SR();
    r.continuous = true;
    r.interimResults = true;
    r.lang = "en-US";

    r.onresult = (e) => {
      JVis.amplitude = Math.min(1, JVis.amplitude + 0.35); // VAD-ish pulse
      let finalText = "", interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const txt = e.results[i][0].transcript;
        e.results[i].isFinal ? (finalText += txt) : (interim += txt);
      }
      const heardLower = (finalText || interim).toLowerCase();

      // barge-in: user speaks while JARVIS is talking → interrupt
      if (speaking && heardLower.trim().length > 2) stopSpeaking();

      if (!finalText) return;
      handleFinal(finalText.trim());
    };

    r.onend = () => { if (enabled) { try { r.start(); } catch (_) {} } };
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        enabled = false;
        onState && onState("blocked");
      }
    };
    return r;
  }

  function stripWake(text) {
    let t = text.toLowerCase();
    for (const w of [...wakeWords].sort((a, b) => b.length - a.length)) {
      if (t.startsWith(w)) return text.slice(w.length).replace(/^[,.\s]+/, "");
      const idx = t.indexOf(w);
      if (idx !== -1) return text.slice(idx + w.length).replace(/^[,.\s]+/, "");
    }
    return null; // wake word not present
  }

  function handleFinal(text) {
    const lower = text.toLowerCase();
    const hasWake = wakeWords.some(w => lower.includes(w));

    if (hasWake) {
      const rest = stripWake(text);
      if (rest && rest.trim().length > 1) {
        dispatch(rest.trim());            // "jarvis open youtube" in one breath
      } else {
        setAwake(true);                    // just "jarvis" → wait for command
        speakSentence("Yes?");
      }
      return;
    }
    if (awake) {                           // command following a bare wake word
      setAwake(false);
      dispatch(text);
    }
    // else: ambient speech, ignored (privacy by design)
  }

  function setAwake(v) {
    awake = v;
    clearTimeout(awakeTimer);
    if (v) {
      onState && onState("awake");
      awakeTimer = setTimeout(() => setAwake(false), 8000); // 8 s command window
    } else {
      onState && onState(enabled ? "listening" : "standby");
    }
  }

  function dispatch(text) {
    stopSpeaking();
    onCommand && onCommand(text);
  }

  /* ---------- public API ---------- */
  return {
    supported,
    init({ wake, command, state }) {
      if (wake && wake.length) wakeWords = wake.map(w => w.toLowerCase());
      onCommand = command;
      onState = state;
    },
    toggle() {
      if (!supported) { onState && onState("unsupported"); return false; }
      enabled = !enabled;
      if (enabled) {
        if (!recognition) recognition = buildRecognition();
        try { recognition.start(); } catch (_) {}
        JVis.state = "listening";
        onState && onState("listening");
      } else {
        try { recognition && recognition.stop(); } catch (_) {}
        setAwake(false);
        JVis.state = "idle";
        onState && onState("standby");
      }
      return enabled;
    },
    speak: speakSentence,
    stop: stopSpeaking,
    isEnabled: () => enabled,
  };
})();
