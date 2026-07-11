"""
FastAPI application. Two WebSockets drive the experience:

  /ws         chat — receives user text, routes commands or streams the brain,
              pushes token-by-token deltas plus state events (thinking/speaking)
  /telemetry  pushes a system snapshot a few times a second for the live widgets

Plus a tiny JSON API for config and hot-reloading plugins, and static hosting
of the frontend so the whole app is a single `python run.py`.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import brain, commands, personality, system_monitor
from backend.memory import memory
from backend.plugins_loader import plugins
from config.settings import settings

app = FastAPI(title="JARVIS")


# ── JSON API ───────────────────────────────────────────────────
@app.get("/api/config")
async def get_config() -> JSONResponse:
    return JSONResponse(
        {
            "name": settings.name,
            "user": settings.user,
            "wake_words": settings.wake_words,
            "online": settings.online,
            "greeting": personality.greeting(),
            "plugins": plugins.names,
        }
    )


@app.post("/api/plugins/reload")
async def reload_plugins() -> JSONResponse:
    loaded = plugins.load()
    return JSONResponse({"reloaded": loaded, "count": len(loaded)})


@app.get("/api/memory")
async def get_memory() -> JSONResponse:
    return JSONResponse({"facts": memory.all_facts(), "history": memory.recent()})


# ── Chat socket ────────────────────────────────────────────────
async def _send(ws: WebSocket, **payload) -> None:
    await ws.send_text(json.dumps(payload))


@app.websocket("/ws")
async def ws_chat(ws: WebSocket) -> None:
    await ws.accept()
    await _send(ws, type="ready", greeting=personality.greeting(), online=settings.online)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
                text = (msg.get("text") or "").strip()
            except json.JSONDecodeError:
                text = raw.strip()
            if not text:
                continue

            memory.add_turn("user", text)
            await _send(ws, type="thinking")

            # 1) deterministic commands / plugins
            result = commands.route(text)
            if result.handled:
                memory.add_turn("assistant", result.reply)
                await _send(ws, type="reply", text=result.reply,
                            tone=personality.tone_of(result.reply), final=True)
                continue

            # 2) stream the brain
            full = []
            await _send(ws, type="stream_start")
            async for chunk in brain.respond(text):
                full.append(chunk)
                await _send(ws, type="stream", text=chunk)
            reply = "".join(full).strip()
            memory.add_turn("assistant", reply)
            await _send(ws, type="reply", text=reply,
                        tone=personality.tone_of(reply), final=True)
    except WebSocketDisconnect:
        pass


# ── Telemetry socket ───────────────────────────────────────────
@app.websocket("/telemetry")
async def ws_telemetry(ws: WebSocket) -> None:
    await ws.accept()
    try:
        while True:
            await ws.send_text(json.dumps(system_monitor.snapshot()))
            await asyncio.sleep(1.5)
    except WebSocketDisconnect:
        pass


# ── Static frontend (mounted last so it doesn't shadow the API) ─
@app.get("/")
async def index() -> FileResponse:
    return FileResponse(settings.frontend_dir / "index.html")


app.mount("/", StaticFiles(directory=settings.frontend_dir), name="frontend")
