# JARVIS MK-II — What's New

This build is a complete, drop-in upgrade. Same `python run.py`, same `.env`,
same plugin format — everything underneath was rebuilt.

## 1. The interface

- Cinematic **boot sequence** with typed diagnostics and a progress bar.
- A fully rewritten **arc-reactor orb**: orbiting particle field, three
  counter-rotating dashed rings, a 72-tick dial, and a 96-bar radial waveform
  that reacts to your actual microphone level and to JARVIS's voice.
- The orb (and the whole HUD) **changes color with state**:
  cyan = standby · teal = listening · amber = processing · bright cyan = responding.
- Glassmorphism panels with HUD corner brackets, drifting grid, scanlines,
  a glitching wordmark, status chips (AI LINK / MIC / UPLINK) and a live clock.
- Telemetry panel: animated CPU / MEMORY / DISK ring gauges, a dual-line
  network sparkline, battery bar, uptime, process count and core temp.
- Synth sound effects (wake chime, send, done, error) generated in-browser —
  no audio files.

## 2. The voice — the big one

- **Full-screen Voice Mode (Ctrl+K)**: a hands-free, GPT-voice-style overlay.
  No wake word needed while it's open — just talk, watch live captions of what
  it heard, and read the reply as it's spoken.
- **Streaming speech**: JARVIS speaks sentence-by-sentence *while* the answer
  is still generating, so it starts talking almost immediately.
- **Barge-in**: start talking over JARVIS and it shuts up and listens.
- **Follow-up window**: for ~8 seconds after it answers, you can reply
  without saying "Jarvis" again — real back-and-forth conversation.
- **Natural voice auto-pick**: it scans your installed voices and prefers the
  neural ones (Microsoft "Natural" voices on Edge, Google voices on Chrome).
  Tip: **Edge has the best-sounding free voices** (Sonia, Aria, Jenny).
- Echo filtering so JARVIS doesn't hear itself through your speakers.
  Still, **headphones give the cleanest experience**.
- Wake word + command in one breath works: "Jarvis, open YouTube."
  Bare "Jarvis" gets a spoken "Yes?" and then listens.

## 3. The brain

- **Claude API integration with true streaming** (tokens render and are spoken
  as they arrive). Paste your key in `.env` → `ANTHROPIC_API_KEY=sk-ant-...`
- A voice-first personality: replies are written to be *spoken* — short,
  natural, no markdown, no emoji, a touch of dry wit.
- **Long-term memory**: "remember that my exam is Monday", "what do you
  remember?", "forget about the exam" — stored in SQLite, survives restarts,
  and is injected into the AI's context so it actually *knows* your facts.
- Conversation history (last 12 turns) carried into every reply.
- No key? The **offline fallback** still handles greetings, time/date, math,
  jokes and small talk — and every command below works without any AI.

## 4. Commands & automation

- Instant, no-AI-latency commands: open apps/sites, web search, play music
  (YouTube), volume set/up/down/mute, screenshots, system status, time/date.
- **Command chaining**: "take a screenshot and open youtube".
- Power commands (shutdown/restart/sleep/lock) exist but stay **disabled**
  until you set `JARVIS_ALLOW_POWER=true`.
- Plugins hot-reload without restarting:
  `curl -X POST http://localhost:8765/api/plugins/reload`
- Included example plugin: "Jarvis, what's the time in Tokyo?"

## 5. Quick start

```bash
cd jarvis
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # then paste your Anthropic key into .env
python run.py
```

Open http://localhost:8765 in **Chrome or Edge**, press **Ctrl+J** to arm the
mic (allow permission), and say: *"Jarvis, system status."*

| Key | Action |
|---|---|
| Ctrl+J | Toggle microphone |
| Ctrl+K | Full-screen voice mode |
| / | Focus the input |
| Esc | Stop speaking / exit voice mode |
| Click the state label | Mute / unmute JARVIS's voice |

Optional extras: `pip install Pillow` (screenshots), `pip install pycaw comtypes`
(exact volume % on Windows).
