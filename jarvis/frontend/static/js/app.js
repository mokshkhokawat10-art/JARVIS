/* ════════════════════════════════════════════════════════════════════
   app.js — orchestration
   Boot sequence → WebSocket chat pipeline → telemetry widgets → hotkeys
   ════════════════════════════════════════════════════════════════════ */
(() => {
  const $ = (id) => document.getElementById(id);
  const chatEl = $("chat"), input = $("input");
  const caption = $("core-caption");
  let chatWS = null, teleWS = null;
  let currentMsgEl = null, sentenceBuf = "";

  /* ─────────────── boot sequence ─────────────── */
  const BOOT_LINES = [
    "[ OK ] Initializing J.A.R.V.I.S core .............. v1.0",
    "[ OK ] Loading neural interface ................... done",
    "[ OK ] Mounting memory banks ...................... done",
    "[ OK ] Calibrating arc reactor .................... 100%",
    "[ OK ] Linking telemetry sensors .................. done",
    "[ OK ] Voice synthesis matrix ..................... ready",
    "[ OK ] Wake word listener ......................... armed",
    "",
    "       All systems nominal. Welcome back.",
  ];
  async function bootSequence() {
    const log = $("boot-log");
    for (const line of BOOT_LINES) {
      log.textContent += line + "\n";
      await new Promise(r => setTimeout(r, 170));
    }
    await new Promise(r => setTimeout(r, 420));
    $("boot").classList.add("done");
    setTimeout(() => $("boot").remove(), 1000);
    caption.textContent = "STANDBY";
  }

  /* ─────────────── clock ─────────────── */
  setInterval(() => {
    const d = new Date();
    $("clock").textContent = d.toLocaleTimeString("en-GB");
    $("date").textContent = d.toLocaleDateString("en-GB",
      { weekday: "long", day: "numeric", month: "long", year: "numeric" }).toUpperCase();
  }, 500);

  /* ─────────────── chat rendering ─────────────── */
  function addMsg(role, text) {
    const div = document.createElement("div");
    div.className = `msg ${role}`;
    div.innerHTML = `<span class="who">${role === "user" ? "YOU" : "JARVIS"}</span><span class="body"></span>`;
    div.querySelector(".body").textContent = text;
    chatEl.appendChild(div);
    chatEl.parentElement.scrollTop = chatEl.parentElement.scrollHeight;
    return div;
  }

  function appendToCurrent(text) {
    if (!currentMsgEl) {
      currentMsgEl = addMsg("jarvis", "");
      currentMsgEl.classList.add("streaming");
    }
    const body = currentMsgEl.querySelector(".body");
    body.textContent += text;
    chatEl.parentElement.scrollTop = chatEl.parentElement.scrollHeight;

    // sentence-buffer for TTS so speech starts before the reply finishes
    sentenceBuf += text;
    const m = sentenceBuf.match(/^(.*?[.!?])(\s|$)/s);
    if (m) {
      JVoice.speak(m[1]);
      sentenceBuf = sentenceBuf.slice(m[0].length);
    }
  }

  function setMood(mood) {
    JVis.mood = mood || "calm";
    document.documentElement.style.setProperty("--mood", JVis.color());
    $("mood").textContent = JVis.mood.toUpperCase();
  }

  /* ─────────────── chat websocket ─────────────── */
  function connectChat() {
    chatWS = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
    chatWS.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      switch (msg.type) {
        case "system":
          $("sys-name").textContent = msg.data.name;
          $("ai-mode").textContent = msg.data.online ? "ONLINE · CLAUDE" : "OFFLINE MODE";
          $("ai-mode").classList.toggle("dim", !msg.data.online);
          JVoice.init({
            wake: msg.data.wake_words,
            command: sendText,
            state: updateVoiceBadge,
          });
          break;
        case "ack":
          setMood(msg.mood);
          JVis.state = "thinking";
          caption.textContent = "PROCESSING";
          break;
        case "reply_start":
          setMood(msg.mood);
          currentMsgEl = null; sentenceBuf = "";
          caption.textContent = "RESPONDING";
          break;
        case "reply_chunk":
          appendToCurrent(msg.text);
          break;
        case "reply_end":
          if (sentenceBuf.trim()) JVoice.speak(sentenceBuf), sentenceBuf = "";
          if (currentMsgEl) currentMsgEl.classList.remove("streaming");
          currentMsgEl = null;
          caption.textContent = JVoice.isEnabled() ? "LISTENING" : "STANDBY";
          if (!window.speechSynthesis || !speechSynthesis.speaking)
            JVis.state = JVoice.isEnabled() ? "listening" : "idle";
          break;
      }
    };
    chatWS.onclose = () => setTimeout(connectChat, 1500);
  }

  function sendText(text) {
    text = (text || "").trim();
    if (!text || !chatWS || chatWS.readyState !== 1) return;
    addMsg("user", text);
    chatWS.send(JSON.stringify({ type: "chat", text }));
    JVis.state = "thinking";
  }

  /* ─────────────── telemetry websocket ─────────────── */
  const fmtUp = (s) => {
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h > 48 ? `${Math.floor(h / 24)}d ${h % 24}h` : `${h}h ${m}m`;
  };
  function connectTelemetry() {
    teleWS = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/telemetry`);
    teleWS.onmessage = (ev) => {
      const { data: d } = JSON.parse(ev.data);
      const set = (key, val) => {
        $(`g-${key}`).textContent = `${val.toFixed(0)}%`;
        const fill = $(`f-${key}`);
        fill.style.width = `${val}%`;
        fill.classList.toggle("hot", val > 85);
      };
      set("cpu", d.cpu);
      set("ram", d.ram.percent);
      set("disk", d.disk.percent);
      $("s-ram").textContent = `${d.ram.used_gb} / ${d.ram.total_gb} GB`;
      if (d.gpu != null) { $("gpu-row").hidden = false; set("gpu", d.gpu); }
      $("net-down").textContent = `${d.net.down_kbps} KB/s`;
      $("net-up").textContent = `${d.net.up_kbps} KB/s`;
      $("uptime").textContent = fmtUp(d.uptime_s);
      $("procs").textContent = d.process_count;
      $("battery").textContent = d.battery
        ? `${d.battery.percent}% ${d.battery.plugged ? "⚡" : ""}` : "AC POWER";
      $("temp").textContent = d.temp_c != null ? `${d.temp_c}°C` : "N/A";
      if ("internet" in d)
        $("internet").textContent = d.internet ? "UPLINK STABLE" : "OFFLINE";
    };
    teleWS.onclose = () => setTimeout(connectTelemetry, 2000);
  }

  /* ─────────────── voice badge ─────────────── */
  function updateVoiceBadge(state) {
    const badge = $("voice-state"), mic = $("mic-btn");
    const map = {
      standby: ["STANDBY", true], listening: ["LISTENING", false],
      awake: ["AWAITING CMD", false], blocked: ["MIC BLOCKED", true],
      unsupported: ["USE CHROME", true],
    };
    const [txt, dim] = map[state] || ["STANDBY", true];
    badge.textContent = txt;
    badge.classList.toggle("dim", dim);
    mic.classList.toggle("live", state === "listening" || state === "awake");
    if (state === "listening") caption.textContent = "LISTENING";
    if (state === "standby") caption.textContent = "STANDBY";
  }

  /* ─────────────── inputs & hotkeys ─────────────── */
  $("send-btn").onclick = () => { sendText(input.value); input.value = ""; };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { sendText(input.value); input.value = ""; }
  });
  $("mic-btn").onclick = () => JVoice.toggle();
  document.querySelectorAll(".chip").forEach(c =>
    c.onclick = () => sendText(c.dataset.cmd));

  addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === "j") { e.preventDefault(); JVoice.toggle(); }
    if (e.key === "Escape") JVoice.stop();
    if (e.key === "/" && document.activeElement !== input) { e.preventDefault(); input.focus(); }
  });

  /* ─────────────── go ─────────────── */
  bootSequence();
  connectChat();
  connectTelemetry();
})();
