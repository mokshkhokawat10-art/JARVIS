/* app.js — mission control. Wires the orb, the voice engine, the chat
   pipeline, telemetry widgets, the boot sequence and every hotkey together. */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const els = {
    boot: $('boot'), bootLines: $('bootLines'), bootFill: $('bootFill'),
    clockTime: $('clockTime'), clockDate: $('clockDate'),
    chipAI: $('chipAI'), chipMic: $('chipMic'), chipNet: $('chipNet'),
    stateLabel: $('stateLabel'), stageHint: $('stageHint'),
    chatLog: $('chatLog'), chatInput: $('chatInput'), sendBtn: $('sendBtn'),
    micBtn: $('micBtn'), voiceModeBtn: $('voiceModeBtn'),
    voiceMode: $('voiceMode'), vmState: $('vmState'),
    vmCaption: $('vmCaption'), vmReply: $('vmReply'), vmClose: $('vmClose'),
    netGraph: $('netGraph'), netDown: $('netDown'), netUp: $('netUp'),
    battVal: $('battVal'), battFill: $('battFill'),
    uptimeVal: $('uptimeVal'), procVal: $('procVal'), tempVal: $('tempVal'),
    toast: $('toast'),
  };

  const state = {
    config: { name: 'JARVIS', user: 'Sir', wake_words: ['jarvis'], online: false },
    micOn: false, vmOpen: false, speakReplies: true, booted: false,
  };

  /* ── pairing token ──────────────────────────────────── */
  // JARVIS prints a link with ?token=... on startup. First visit stores
  // it (localStorage is the one deliberate exception to "no client
  // persistence" here — it's an opaque pairing secret, not app data) and
  // strips it from the address bar so it doesn't linger in history.
  const TOKEN_KEY = 'jarvis_token';
  function resolveToken() {
    const params = new URLSearchParams(location.search);
    const fromUrl = params.get('token');
    if (fromUrl) {
      try { localStorage.setItem(TOKEN_KEY, fromUrl); } catch (_) {}
      params.delete('token');
      const rest = params.toString();
      history.replaceState(null, '', location.pathname + (rest ? '?' + rest : '') + location.hash);
      return fromUrl;
    }
    try { return localStorage.getItem(TOKEN_KEY) || ''; } catch (_) { return ''; }
  }
  const authToken = resolveToken();

  /* ── tiny synth SFX (no audio assets needed) ────────── */
  const sfx = (() => {
    let ctx = null;
    const ac = () => (ctx = ctx || new (window.AudioContext || window.webkitAudioContext)());
    function tone(f0, f1, dur, type, gain) {
      try {
        const c = ac(), o = c.createOscillator(), g = c.createGain();
        o.type = type || 'sine';
        o.frequency.setValueAtTime(f0, c.currentTime);
        if (f1) o.frequency.exponentialRampToValueAtTime(f1, c.currentTime + dur);
        g.gain.setValueAtTime(gain || 0.07, c.currentTime);
        g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + dur);
        o.connect(g).connect(c.destination);
        o.start(); o.stop(c.currentTime + dur);
      } catch (_) {}
    }
    return {
      unlock: () => { try { ac().resume(); } catch (_) {} },
      wake: () => { tone(740, 1180, 0.14, 'sine', 0.09); setTimeout(() => tone(1180, 1560, 0.12, 'sine', 0.07), 110); },
      send: () => tone(520, 780, 0.09, 'triangle', 0.05),
      done: () => tone(920, 660, 0.12, 'sine', 0.045),
      err:  () => tone(220, 150, 0.28, 'sawtooth', 0.06),
    };
  })();

  /* ── orbs ───────────────────────────────────────────── */
  const orb = new Orb($('orbCanvas'), { scale: 0.8 });
  const vmOrb = new Orb($('voiceOrbCanvas'), { scale: 0.6, particles: 140 });
  orb.start();

  const STATE_LABELS = { idle: 'STANDBY', listening: 'LISTENING', thinking: 'PROCESSING', speaking: 'RESPONDING' };
  function setUIState(s) {
    document.body.dataset.state = s;
    orb.setState(s); vmOrb.setState(s);
    els.stateLabel.textContent = STATE_LABELS[s] || 'STANDBY';
    els.vmState.textContent = els.stateLabel.textContent;
  }

  // synthetic amplitude while the TTS voice is talking
  let speakAnim = null;
  function startSpeakEnv() {
    stopSpeakEnv();
    const f = () => {
      const t = performance.now() / 1000;
      const v = 0.32 + 0.30 * Math.abs(Math.sin(t * 7.3)) + 0.22 * Math.abs(Math.sin(t * 13.7 + 1.3));
      orb.setLevel(v); vmOrb.setLevel(v);
      speakAnim = requestAnimationFrame(f);
    };
    f();
  }
  function stopSpeakEnv() {
    if (speakAnim) cancelAnimationFrame(speakAnim);
    speakAnim = null;
    orb.setLevel(0); vmOrb.setLevel(0);
  }

  /* ── voice engine wiring ────────────────────────────── */
  const voice = new VoiceEngine();
  const ACKS = ['Yes?', 'Sir?', 'Listening.', 'Go ahead.', 'At your service.'];

  voice.onLevel = (v) => {
    if (voice.speaking) return;
    if (document.body.dataset.state === 'listening' || state.vmOpen) { orb.setLevel(v); vmOrb.setLevel(v); }
  };
  voice.onWake = () => { sfx.wake(); setUIState('listening'); voice.speak(pick(ACKS)); };
  voice.onWakeTimeout = () => { if (!state.vmOpen) setUIState('idle'); };
  voice.onCommand = (text) => submit(text, true);
  voice.onInterim = (raw) => {
    if (state.vmOpen) els.vmCaption.innerHTML = '<span class="interim">' + esc(raw) + '</span>';
  };
  voice.onSpeakStart = () => { setUIState('speaking'); startSpeakEnv(); };
  voice.onSpeakEnd = () => {
    stopSpeakEnv();
    if (state.vmOpen) { setUIState('listening'); return; }
    voice.openConversationWindow(8000);       // follow up without the wake word
    setUIState(voice.awaitingCommand ? 'listening' : 'idle');
  };
  voice.onMicState = (s) => {
    els.micBtn.classList.toggle('live', s === 'live');
    els.micBtn.classList.toggle('blocked', s === 'blocked');
    chip(els.chipMic, s === 'live' ? 'on' : s === 'blocked' ? 'err' : 'off');
    if (s === 'blocked') toast('MICROPHONE BLOCKED — allow it in the address-bar site settings');
    if (s === 'unsupported') toast('VOICE NEEDS CHROME OR EDGE — typing still works');
    setHint();
  };

  function pick(a) { return a[Math.floor(Math.random() * a.length)]; }
  function shouldSpeak() { return state.speakReplies && voice.ttsAvailable; }

  /* ── chat websocket ─────────────────────────────────── */
  let ws = null, streamEl = null, streamBody = null, streamText = '';
  const wsUrl = (path) => (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + path;

  function connectChat() {
    ws = new WebSocket(wsUrl('/ws'));
    ws.onopen = () => { chip(els.chipNet, 'on'); ws.send(JSON.stringify({ token: authToken })); };
    ws.onclose = (e) => {
      chip(els.chipNet, 'err');
      if (e.code === 4401) toast('PAIRING REQUIRED — reopen the link JARVIS printed on startup');
      setTimeout(connectChat, 2000);
    };
    ws.onerror = () => { try { ws.close(); } catch (_) {} };
    ws.onmessage = (e) => { try { handleMsg(JSON.parse(e.data)); } catch (_) {} };
  }

  function handleMsg(m) {
    switch (m.type) {
      case 'config': {
        const first = !state.booted;
        state.booted = true;
        state.config = m;
        voice.configure({ wakeWords: m.wake_words });
        chip(els.chipAI, m.online ? 'on' : 'warn');
        els.chipAI.querySelector('span').textContent = m.online ? 'AI LINK' : 'AI OFFLINE';
        els.chipAI.title = 'Brain: ' + m.model;
        setHint();
        if (first && m.greeting) {
          addMsg('ai', m.greeting, m.online ? 'AI' : 'OFFLINE');
          if (shouldSpeak()) voice.speak(m.greeting);
        }
        break;
      }
      case 'start': {
        setUIState('thinking');
        streamText = '';
        streamEl = addMsg('ai', '', state.config.online ? 'AI' : 'OFFLINE', true);
        streamBody = streamEl.querySelector('.body');
        if (shouldSpeak()) voice.beginStream();
        break;
      }
      case 'token': {
        if (!streamEl) break;
        streamText += m.text;
        streamBody.textContent = streamText;
        scrollLog();
        if (state.vmOpen) els.vmReply.textContent = streamText;
        if (shouldSpeak()) voice.feedToken(m.text);
        break;
      }
      case 'done': {
        if (streamEl) {
          streamEl.classList.remove('streaming');
          if (!streamText) streamBody.textContent = m.text;
          const tagEl = streamEl.querySelector('.tag');
          if (tagEl) tagEl.textContent = tagFor(m.source);
          if (shouldSpeak()) voice.endStream();
          streamEl = null; streamBody = null;
        } else {
          addMsg('ai', m.text, tagFor(m.source));
          if (state.vmOpen) els.vmReply.textContent = m.text;
          if (shouldSpeak()) voice.speak(m.text);
        }
        if (!shouldSpeak()) setUIState(state.vmOpen ? 'listening' : 'idle');
        sfx.done();
        scrollLog();
        break;
      }
      case 'error': {
        addMsg('ai', m.text || 'Subsystem error.', 'SYS');
        sfx.err();
        setUIState('idle');
        break;
      }
      case 'notify': {
        // An unprompted push (e.g. a reminder firing) — not a reply to
        // anything we asked, so it never touches streamEl/streaming state.
        addMsg('ai', m.text, m.kind === 'reminder' ? 'REMINDER' : 'NOTICE');
        sfx.wake();
        scrollLog();
        break;
      }
    }
  }

  function tagFor(src) {
    return {
      ai: 'AI', offline: 'OFFLINE', command: 'CMD', plugin: 'PLUGIN',
      'ai-partial-fallback': 'AI*',
    }[src] || 'SYS';
  }

  function submit(text, fromVoice) {
    text = String(text || '').trim();
    if (!text) return;
    sfx.send();
    addMsg('user', text, fromVoice ? 'VOICE' : 'TYPED');
    if (state.vmOpen) { els.vmCaption.textContent = text; els.vmReply.textContent = ''; }
    if (ws && ws.readyState === 1) {
      ws.send(JSON.stringify({ text }));
      setUIState('thinking');
    } else {
      addMsg('ai', 'Uplink is down — reconnecting. Give me a second and try again.', 'SYS');
      sfx.err();
    }
  }

  /* ── chat log ───────────────────────────────────────── */
  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function stamp() {
    const d = new Date();
    return [d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, '0')).join(':');
  }
  function addMsg(role, text, tag, streaming) {
    const el = document.createElement('div');
    el.className = 'msg ' + role + (streaming ? ' streaming' : '');
    const who = role === 'user' ? (state.config.user || 'YOU').toUpperCase() : (state.config.name || 'JARVIS');
    el.innerHTML =
      '<div class="meta"><span class="who">' + esc(who) + '</span>' +
      '<span class="time">' + stamp() + '</span>' +
      (tag ? '<span class="tag">' + esc(tag) + '</span>' : '') + '</div>' +
      '<div class="body"></div>';
    el.querySelector('.body').textContent = text;
    els.chatLog.appendChild(el);
    while (els.chatLog.children.length > 120) els.chatLog.removeChild(els.chatLog.firstChild);
    scrollLog();
    return el;
  }
  function scrollLog() { els.chatLog.scrollTop = els.chatLog.scrollHeight; }

  function chip(el, mode) {
    el.classList.remove('on', 'warn', 'err');
    if (mode !== 'off') el.classList.add(mode);
  }

  function toast(msg, ms) {
    els.toast.textContent = msg;
    els.toast.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { els.toast.hidden = true; }, ms || 2800);
  }

  function setHint() {
    const w = (state.config.wake_words && state.config.wake_words[0]) || 'jarvis';
    els.stageHint.textContent = state.micOn
      ? 'Say \u201C' + w + '\u2026\u201D \u2014 or talk over me to interrupt'
      : 'Press Ctrl+J to arm the mic \u00B7 Ctrl+K for voice mode \u00B7 or just type below';
  }

  /* ── telemetry ──────────────────────────────────────── */
  const CIRC = 2 * Math.PI * 50;
  const netHist = { up: new Array(60).fill(0), down: new Array(60).fill(0) };

  function connectTelemetry() {
    const t = new WebSocket(wsUrl('/telemetry'));
    t.onopen = () => t.send(JSON.stringify({ token: authToken }));
    t.onmessage = (e) => { try { renderTelemetry(JSON.parse(e.data)); } catch (_) {} };
    t.onclose = () => setTimeout(connectTelemetry, 3000);
    t.onerror = () => { try { t.close(); } catch (_) {} };
  }

  function gauge(id, pct) {
    const g = $(id);
    if (!g) return;
    g.querySelector('.gauge-fill').style.strokeDashoffset = CIRC * (1 - Math.min(100, pct) / 100);
    g.querySelector('.gauge-val').innerHTML = Math.round(pct) + '<small>%</small>';
    g.classList.toggle('hot', pct >= 70 && pct < 90);
    g.classList.toggle('crit', pct >= 90);
  }

  function renderTelemetry(s) {
    gauge('gCpu', s.cpu || 0);
    gauge('gRam', s.ram ? s.ram.percent : 0);
    gauge('gDisk', s.disk ? s.disk.percent : 0);

    if (s.net) {
      els.netDown.textContent = fmtRate(s.net.down_kbps);
      els.netUp.textContent = fmtRate(s.net.up_kbps);
      netHist.down.push(s.net.down_kbps); netHist.down.shift();
      netHist.up.push(s.net.up_kbps); netHist.up.shift();
      drawNet();
    }
    if (s.battery) {
      els.battVal.textContent = s.battery.percent + '%' + (s.battery.plugged ? ' \u26A1' : '');
      els.battFill.style.width = s.battery.percent + '%';
    } else {
      els.battVal.textContent = 'AC POWER';
      els.battFill.style.width = '100%';
    }
    els.uptimeVal.textContent = fmtUptime(s.uptime_s || 0);
    els.procVal.textContent = s.procs != null ? s.procs : '\u2014';
    els.tempVal.textContent = s.temp_c != null ? s.temp_c + '\u00B0C' : '\u2014';
  }

  function fmtRate(kbps) {
    if (kbps >= 1024) return (kbps / 1024).toFixed(1) + ' M';
    return Math.round(kbps);
  }
  function fmtUptime(sec) {
    const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
    return (d ? d + 'd ' : '') + h + 'h ' + m + 'm';
  }

  function drawNet() {
    const cv = els.netGraph, c = cv.getContext('2d');
    const w = cv.width, h = cv.height;
    c.clearRect(0, 0, w, h);
    const max = Math.max(50, ...netHist.down, ...netHist.up);
    const line = (arr, color) => {
      c.beginPath();
      arr.forEach((v, i) => {
        const x = (i / (arr.length - 1)) * w;
        const y = h - 3 - (v / max) * (h - 8);
        i ? c.lineTo(x, y) : c.moveTo(x, y);
      });
      c.strokeStyle = color;
      c.lineWidth = 2;
      c.shadowColor = color;
      c.shadowBlur = 6;
      c.stroke();
      c.shadowBlur = 0;
    };
    line(netHist.down, 'rgba(53,224,255,.9)');
    line(netHist.up, 'rgba(77,255,195,.75)');
  }

  /* ── clock ──────────────────────────────────────────── */
  const DAYS = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];
  const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];
  function tickClock() {
    const d = new Date();
    els.clockTime.textContent = [d.getHours(), d.getMinutes(), d.getSeconds()]
      .map((n) => String(n).padStart(2, '0')).join(':');
    els.clockDate.textContent = DAYS[d.getDay()] + ' ' + String(d.getDate()).padStart(2, '0') +
      ' ' + MONTHS[d.getMonth()] + ' ' + d.getFullYear();
  }
  setInterval(tickClock, 1000); tickClock();

  /* ── boot sequence ──────────────────────────────────── */
  const BOOT_LINES = [
    '> KERNEL ............................ ONLINE',
    '> NEURAL LATTICE .................... CALIBRATED',
    '> SENSOR ARRAY ...................... SYNCED',
    '> AUDIO SUBSYSTEM ................... ARMED',
    '> UPLINK HANDSHAKE .................. ESTABLISHED',
    '> HOLOGRAPHIC PROJECTORS ............ READY',
    '> ALL SYSTEMS ....................... NOMINAL',
  ];
  async function runBoot() {
    for (let i = 0; i < BOOT_LINES.length; i++) {
      const div = document.createElement('div');
      els.bootLines.appendChild(div);
      const line = BOOT_LINES[i];
      for (let j = 0; j <= line.length; j += 3) {
        div.textContent = line.slice(0, j);
        await sleep(8);
      }
      div.textContent = line;
      div.classList.add('ok');
      els.bootFill.style.width = Math.round(((i + 1) / BOOT_LINES.length) * 100) + '%';
      await sleep(60);
    }
    await sleep(420);
    els.boot.classList.add('done');
    setTimeout(() => els.boot.remove(), 900);
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  /* ── mic & voice mode ───────────────────────────────── */
  async function toggleMic() {
    sfx.unlock();
    if (voice.micState === 'unsupported') { toast('VOICE NEEDS CHROME OR EDGE'); return; }
    if (state.micOn) {
      voice.disable();
      state.micOn = false;
      if (state.vmOpen) closeVoiceMode();
      setUIState('idle');
    } else {
      state.micOn = await voice.enable();
      if (state.micOn) { sfx.wake(); setUIState('idle'); }
    }
    setHint();
  }

  async function openVoiceMode() {
    sfx.unlock();
    if (!state.micOn) { await toggleMic(); if (!state.micOn) return; }
    state.vmOpen = true;
    els.voiceMode.hidden = false;
    els.vmCaption.textContent = '';
    els.vmReply.textContent = '';
    vmOrb._resize();
    vmOrb.start();
    voice.setAlwaysOn(true);
    setUIState('listening');
  }

  function closeVoiceMode() {
    state.vmOpen = false;
    els.voiceMode.hidden = true;
    voice.setAlwaysOn(false);
    voice.cancelSpeech();
    vmOrb.stop();
    setUIState('idle');
  }

  /* ── inputs & hotkeys ───────────────────────────────── */
  els.sendBtn.addEventListener('click', () => { submit(els.chatInput.value, false); els.chatInput.value = ''; });
  els.chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { submit(els.chatInput.value, false); els.chatInput.value = ''; }
  });
  els.micBtn.addEventListener('click', toggleMic);
  els.voiceModeBtn.addEventListener('click', () => (state.vmOpen ? closeVoiceMode() : openVoiceMode()));
  els.vmClose.addEventListener('click', closeVoiceMode);
  els.stateLabel.parentElement.addEventListener('click', () => {
    state.speakReplies = !state.speakReplies;
    if (!state.speakReplies) voice.cancelSpeech();
    toast(state.speakReplies ? 'VOICE OUTPUT ON' : 'VOICE OUTPUT MUTED');
  });

  window.addEventListener('keydown', (e) => {
    const typing = document.activeElement === els.chatInput;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'j') { e.preventDefault(); toggleMic(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      state.vmOpen ? closeVoiceMode() : openVoiceMode();
    } else if (e.key === '/' && !typing) { e.preventDefault(); els.chatInput.focus(); }
    else if (e.key === 'Escape') {
      voice.cancelSpeech();
      if (state.vmOpen) closeVoiceMode(); else setUIState('idle');
    }
  });
  window.addEventListener('pointerdown', sfx.unlock, { once: true });

  /* ── ignition ───────────────────────────────────────── */
  setUIState('idle');
  setHint();
  runBoot();
  connectChat();
  connectTelemetry();
})();
