# J.A.R.V.I.S — Just A Rather Very Intelligent System

A real-time, voice-driven AI desktop assistant with a cinematic holographic interface.
Python + FastAPI backend, zero-build web frontend, Claude-powered brain with an offline
fallback, live system telemetry, desktop automation, long-term memory, and a drop-in
plugin architecture.

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser (Chrome/Edge)                                          │
│  ├─ Arc-reactor orb · particles · waveform   (canvas, orb.js)   │
│  ├─ Wake word + STT + female TTS             (voice.js)         │
│  └─ Chat / telemetry widgets / hotkeys       (app.js)           │
│           │  WebSocket /ws            │ WebSocket /telemetry    │
├───────────▼───────────────────────────▼─────────────────────────┤
│  FastAPI backend (backend/server.py)                            │
│  ├─ commands.py   intent router + command chaining              │
│  ├─ brain.py      Claude API (streaming) ⇄ offline fallback     │
│  ├─ memory.py     SQLite history + facts + semantic search      │
│  ├─ personality.py persona + emotional tone                     │
│  ├─ automation.py apps · sites · media · volume · screenshots…  │
│  ├─ system_monitor.py  CPU/RAM/disk/GPU/battery/net/temp        │
│  └─ plugins_loader.py  hot-loadable plugins/                    │
└──────────────────────────────────────────────────────────────────┘
```

## 1. Requirements

- Python 3.10+
- **Chrome or Edge** for voice features (the Web Speech API powers wake word + STT;
  typing works in any browser)
- Optional: an Anthropic API key for full AI intelligence

## 2. Install

```bash
cd jarvis
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## 3. Configure

```bash
# copy the template, then edit it
cp .env.example .env        # Windows: copy .env.example .env
```

Open `.env` and paste your key:

```
ANTHROPIC_API_KEY=sk-ant-...
```

No key? JARVIS still runs in **offline mode**: voice, GUI, automation, monitoring and
memory all work; conversation falls back to a local rule-based engine.

## 4. Run

```bash
python run.py
```

Your browser opens `http://localhost:8765`, plays the boot sequence, and you're live.

| Action | How |
|---|---|
| Enable voice | Click the mic, or press **Ctrl+J** (allow microphone access) |
| Talk to it | Say **"Jarvis, open YouTube"** — or just **"Jarvis"**, wait for *"Yes?"*, then speak |
| Interrupt speech | Start talking over it, or press **Esc** |
| Focus the input | Press **/** |
| Type instead | Just type and hit Enter |

### Things to say

```
Jarvis, what time is it?
Jarvis, open chrome
Jarvis, search for raycasting tutorials
Jarvis, play lofi hip hop
Jarvis, take a screenshot and open youtube      ← command chaining
Jarvis, system status
Jarvis, set volume to 40
Jarvis, remember that my exam is on Monday
Jarvis, what do you remember?
Jarvis, what's the time in Tokyo?               ← handled by the example plugin
```

## 5. Plugin creation guide

A plugin is a folder in `plugins/` containing a `plugin.py` with three things:

```python
# plugins/dice/plugin.py
import random

NAME = "dice"
PATTERNS = [r"roll (?:a )?d(\d+)"]          # regexes tested on lowercase input

def handle(match, text):                     # return the spoken reply
    sides = int(match.group(1))
    return f"You rolled a {random.randint(1, sides)}."
```

Reload without restarting:

```bash
curl -X POST http://localhost:8765/api/plugins/reload
```

Plugins run before the AI brain, so they can override anything. Use them to add
vision (OpenCV + face_recognition), email (smtplib), reminders (sched/APScheduler),
smart-home calls — anything Python can do.

## 6. Wake word customization

Edit `.env`:

```
JARVIS_WAKE_WORDS=friday,hey friday,computer
JARVIS_NAME=FRIDAY
```

Restart. The backend pushes the wake words to the browser on connect — no frontend
changes needed. (Recognition is transcript-matching; for ultra-low-latency offline
wake words you can later swap in Picovoice Porcupine inside a plugin.)

## 7. Build a desktop executable

Package the backend with PyInstaller; the UI is served locally so the exe is the app:

```bash
pip install pyinstaller
pyinstaller run.py --name JARVIS --onefile \
  --add-data "frontend:frontend" \
  --add-data "plugins:plugins" \
  --add-data "config:config"
# Windows: use ; instead of : in --add-data, e.g. "frontend;frontend"
```

The binary lands in `dist/`. For a true windowed desktop app later, wrap the same
server with **pywebview** or **Tauri** pointing at `http://localhost:8765`.

## 8. Security notes

- Power commands (shutdown/restart/sleep) are **disabled by default**
  (`JARVIS_ALLOW_POWER=true` to enable).
- The server binds to all interfaces by default for LAN access from your phone;
  set `JARVIS_HOST=127.0.0.1` to keep it local-only.
- Speech recognition only acts after a wake word; ambient talk is discarded.
- Plugins run in-process — only install plugins you trust.

## 9. Roadmap hooks (already wired for)

| Feature | Where to plug it in |
|---|---|
| Face-recognition login | Plugin using `opencv-python` + `face_recognition`; gate `/ws` on a token it issues |
| OCR / object detection | Plugin: `pytesseract` / `ultralytics` YOLO on webcam frames |
| Whisper offline STT | Replace voice.js STT with a `/stt` endpoint running `faster-whisper` |
| Local LLM (no API) | In `brain.py`, point `_respond_online` at Ollama's `http://localhost:11434/api/chat` |
| Vector memory | Swap `Memory.search` for `chromadb` or `sqlite-vec` embeddings |
| Email / reminders | Plugins with `smtplib` / `apscheduler` |

## 10. Troubleshooting

- **Mic badge says "USE CHROME"** — Firefox/Safari don't expose the Web Speech
  recognition API. Use Chrome or Edge.
- **No sound** — some browsers require one click on the page before TTS is allowed.
- **"MIC BLOCKED"** — re-enable microphone permission in the address-bar site settings.
- **Volume control on Windows** — `pip install pycaw comtypes`.
- **Port in use** — `python run.py --port 9000`.

---
Built for Moksh. Now go say "Jarvis, system status" and feel like Tony Stark.
