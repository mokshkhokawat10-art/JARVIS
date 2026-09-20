"""FastAPI backend.

Routes
  WS  /ws                    chat pipeline: plugins → commands → streaming brain
  WS  /telemetry             system stats pushed every 2 seconds
  POST /api/plugins/reload   hot-reload plugins/
  GET  /api/health           liveness + mode
  /                          static holographic frontend
"""
import asyncio
import json
import logging
import random

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from backend import commands, scheduler
from backend.auth import authenticate_ws, require_token
from backend.brain import brain
from backend.logging_config import LOG_FILE
from backend.memory import memory
from backend.personality import STARTUP_LINES, format_line
from backend.plugins_loader import plugins
from backend.system_monitor import get_stats
from config.settings import settings

logger = logging.getLogger(__name__)

app = FastAPI(title="J.A.R.V.I.S", version="2.0")

# Clients currently connected to /ws — lets background features (e.g. a
# future reminder scheduler) push a message outside any request/response
# turn. Populated/removed around each connection's lifetime below.
CLIENTS: set[WebSocket] = set()


async def broadcast(payload: dict) -> None:
    dead = []
    for client in CLIENTS:
        try:
            await client.send_json(payload)
        except Exception:
            dead.append(client)
    for client in dead:
        CLIENTS.discard(client)


@app.on_event("startup")
async def _start_background_tasks() -> None:
    scheduler.start(broadcast)


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "name": settings.name,
        "online": settings.online,
        "model": settings.model if settings.online else None,
        "plugins": [p["name"] for p in plugins.plugins],
        "plugin_errors": plugins.errors,
        "log_file": str(LOG_FILE),
    }


@app.post("/api/plugins/reload")
def reload_plugins(_: None = Depends(require_token)) -> dict:
    names = plugins.reload()
    return {"ok": True, "plugins": names, "errors": plugins.errors}


@app.websocket("/ws")
async def ws_chat(ws: WebSocket) -> None:
    await ws.accept()
    if not await authenticate_ws(ws):
        return
    CLIENTS.add(ws)
    try:
        await ws.send_json({
            "type": "config",
            "name": settings.name,
            "user": settings.user,
            "wake_words": settings.wake_words,
            "online": settings.online,
            "model": settings.model if settings.online else "offline fallback",
            "greeting": format_line(random.choice(STARTUP_LINES)),
        })
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            text = (data.get("text") or "").strip()
            if not text:
                continue

            memory.add_message("user", text)

            # 1) plugins get first refusal
            reply = plugins.try_handle(text)
            source = "plugin"

            # 2) built-in commands
            if reply is None:
                reply = commands.try_handle(text)
                source = "command"

            if reply is not None:
                memory.add_message("assistant", reply)
                await ws.send_json({"type": "done", "text": reply, "source": source})
                continue

            # 3) the brain — streamed
            await ws.send_json({"type": "start"})
            full = ""
            result: dict = {}
            try:
                async for token in brain.stream_reply(
                    text, memory.recent_messages(), memory.relevant_facts_text(text), result
                ):
                    full += token
                    await ws.send_json({"type": "token", "text": token})
            except Exception:
                logger.exception("Brain streaming failed")
            if not full.strip():
                full = f"Apologies, {settings.user} — I lost my train of thought. Try that once more."
            memory.add_message("assistant", full)
            await ws.send_json({
                "type": "done",
                "text": full,
                "source": result.get("source", "offline"),
            })
    except WebSocketDisconnect:
        pass
    finally:
        CLIENTS.discard(ws)


@app.websocket("/telemetry")
async def ws_telemetry(ws: WebSocket) -> None:
    await ws.accept()
    if not await authenticate_ws(ws):
        return
    try:
        while True:
            await ws.send_json({"type": "stats", **get_stats()})
            await asyncio.sleep(2)
    except (WebSocketDisconnect, RuntimeError):
        pass


# Static frontend — mounted last so /api and websockets resolve first.
app.mount("/", StaticFiles(directory=str(settings.frontend_dir), html=True), name="frontend")
