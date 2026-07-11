"""J.A.R.V.I.S backend server.

- Serves the holographic frontend
- /ws        : main duplex channel (chat in → routed/streamed reply out)
- /telemetry : 1 Hz system-stats stream
- /api/*     : small REST surface for status & plugin reload
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.core.brain import brain
from backend.core.memory import memory
from backend.core.personality import personality
from backend.modules import commands, system_monitor
from backend.plugins_loader import plugin_manager
from config.settings import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("jarvis.server")

app = FastAPI(title="JARVIS", version="1.0.0")
app.mount("/static", StaticFiles(directory=settings.frontend_dir / "static"), name="static")


@app.get("/")
async def index():
    return FileResponse(settings.frontend_dir / "index.html")


@app.get("/api/status")
async def status():
    return JSONResponse({
        "name": settings.assistant_name,
        "online_brain": brain.online,
        "model": settings.ai_model if brain.online else "offline-fallback",
        "wake_words": settings.wake_words,
        "plugins": plugin_manager.list_names(),
        "facts_stored": len(memory.all_facts(limit=1000)),
    })


@app.post("/api/plugins/reload")
async def reload_plugins():
    plugin_manager.load_all()
    return {"ok": True, "plugins": plugin_manager.list_names()}


@app.websocket("/telemetry")
async def telemetry(ws: WebSocket):
    await ws.accept()
    tick = 0
    try:
        while True:
            snap = system_monitor.snapshot(check_internet=(tick % 15 == 0))
            await ws.send_text(json.dumps({"type": "telemetry", "data": snap}))
            tick += 1
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, RuntimeError):
        pass


@app.websocket("/ws")
async def chat(ws: WebSocket):
    await ws.accept()
    await ws.send_text(json.dumps({
        "type": "system",
        "data": {"name": settings.assistant_name, "online": brain.online,
                 "wake_words": settings.wake_words},
    }))
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                msg = {"type": "chat", "text": raw}

            if msg.get("type") != "chat":
                continue
            user_text = (msg.get("text") or "").strip()
            if not user_text:
                continue

            log.info("USER: %s", user_text)
            await ws.send_text(json.dumps({"type": "ack", "text": personality.ack(),
                                           "mood": personality.mood}))

            # 1) try local command routing (instant, no AI needed)
            context_note = ""
            routed = commands.route(user_text)
            if routed is not None and not brain.online:
                # offline: routed result IS the reply
                await ws.send_text(json.dumps({"type": "reply_start", "mood": personality.mood}))
                await ws.send_text(json.dumps({"type": "reply_chunk", "text": routed}))
                await ws.send_text(json.dumps({"type": "reply_end"}))
                memory.add_turn("user", user_text)
                memory.add_turn("assistant", routed)
                continue
            if routed is not None:
                context_note = f"Automation executed. Result: {routed}"

            # 2) stream from the brain (with context note if a command ran)
            await ws.send_text(json.dumps({"type": "reply_start", "mood": personality.mood}))
            try:
                async for chunk in brain.respond(user_text, context_note):
                    await ws.send_text(json.dumps({"type": "reply_chunk", "text": chunk}))
            except Exception as exc:
                log.exception("Brain failure")
                await ws.send_text(json.dumps({"type": "reply_chunk",
                                               "text": f"Apologies — internal fault: {exc}"}))
            await ws.send_text(json.dumps({"type": "reply_end"}))
    except (WebSocketDisconnect, RuntimeError):
        log.info("Client disconnected.")
