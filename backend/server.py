"""FastAPI backend.

Routes
  WS  /ws                    chat pipeline: plugins → commands → streaming brain
  WS  /telemetry             system stats (+ smart-home snapshot) every 2 seconds
  POST /api/plugins/reload   hot-reload plugins/
  GET  /api/health           liveness + mode
  GET  /api/reminders        upcoming reminders (read-only; create/cancel via /ws chat)
  GET  /api/notes            saved notes (read-only; create via /ws chat)
  GET  /api/todos            to-do list (read-only; create/complete via /ws chat)
  GET  /api/email/summary    unread count + latest senders (read-only; send via /ws chat)
  GET  /api/calendar/agenda  today's + tomorrow's events (read-only)
  /                          static UI
"""
import asyncio
import json
import logging
import random

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from backend import calendar_feed, commands, email_client, scheduler, smarthome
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
        "smarthome_configured": smarthome.configured(),
    }


@app.post("/api/plugins/reload")
def reload_plugins(_: None = Depends(require_token)) -> dict:
    names = plugins.reload()
    return {"ok": True, "plugins": names, "errors": plugins.errors}


# ── read-only panel data ──────────────────────────────────
# Every panel below is read-only over REST; creating/changing something
# (a new reminder, marking a todo done, sending an email) goes through the
# existing /ws chat pipeline instead of a parallel write API — that reuses
# the already-tested plugin dispatch, including every safety gate, rather
# than duplicating that logic here.

@app.get("/api/reminders")
def api_reminders(_: None = Depends(require_token)) -> dict:
    return {"reminders": memory.upcoming_reminders(limit=20)}


@app.get("/api/notes")
def api_notes(_: None = Depends(require_token)) -> dict:
    return {"notes": memory.list_notes(limit=20)}


@app.get("/api/todos")
def api_todos(_: None = Depends(require_token)) -> dict:
    return {"todos": memory.list_todos(limit=30)}


@app.get("/api/email/summary")
def api_email_summary(_: None = Depends(require_token)) -> dict:
    if not email_client.configured():
        return {"configured": False}
    try:
        summary = email_client.unread_summary(limit=5)
    except Exception as exc:
        logger.exception("Email summary fetch failed")
        return {"configured": True, "error": str(exc)}
    return {"configured": True, **summary}


@app.get("/api/calendar/agenda")
def api_calendar_agenda(_: None = Depends(require_token)) -> dict:
    if not calendar_feed.configured():
        return {"configured": False}
    import datetime as dt

    def serialize(events):
        return [
            {"summary": e["summary"], "start": e["start"].isoformat(),
             "end": e["end"].isoformat() if e["end"] else None}
            for e in events
        ]

    try:
        today = dt.datetime.now().date()
        tomorrow = today + dt.timedelta(days=1)
        return {
            "configured": True,
            "today": serialize(calendar_feed.events_on(today)),
            "tomorrow": serialize(calendar_feed.events_on(tomorrow)),
        }
    except calendar_feed.CalendarError as exc:
        logger.exception("Calendar agenda fetch failed")
        return {"configured": True, "error": str(exc)}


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
        history = memory.recent_messages()
        if history:
            await ws.send_json({"type": "history", "messages": history})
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
            payload = {"type": "stats", **get_stats()}
            if smarthome.configured():
                try:
                    payload["smarthome"] = [
                        {"entity_id": s["entity_id"], "state": s.get("state"),
                         "friendly_name": (s.get("attributes") or {}).get("friendly_name") or s["entity_id"]}
                        for s in smarthome.get_states()
                    ]
                except smarthome.HomeAssistantError:
                    payload["smarthome"] = None  # unreachable this tick; cache may recover next poll
            await ws.send_json(payload)
            await asyncio.sleep(2)
    except (WebSocketDisconnect, RuntimeError):
        pass


# Static frontend — mounted last so /api and websockets resolve first.
app.mount("/", StaticFiles(directory=str(settings.frontend_dir), html=True), name="frontend")
