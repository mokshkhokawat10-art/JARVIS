"""Shared-secret auth for the REST and WebSocket surfaces.

Single-user app, so one bearer token (JARVIS_AUTH_TOKEN) is enough — not
a full account system. Enforced on everything that can execute an action
(/ws, /telemetry, /api/plugins/reload); GET /api/health stays open since
it carries no secrets and is useful as a plain liveness probe.
"""
import asyncio
import hmac
import json

from fastapi import Header, HTTPException
from starlette.websockets import WebSocket, WebSocketDisconnect

from config.settings import settings


def _matches(token: str | None) -> bool:
    return bool(token) and hmac.compare_digest(token, settings.auth_token)


def require_token(authorization: str | None = Header(default=None)) -> None:
    """FastAPI dependency for REST endpoints: `Authorization: Bearer <token>`."""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not _matches(token):
        raise HTTPException(status_code=401, detail="Missing or invalid token.")


async def authenticate_ws(ws: WebSocket, timeout: float = 10.0) -> bool:
    """Browsers can't set custom headers on a WS handshake and a ?token=
    query string would leak into logs/history, so the client's first sent
    frame must carry the token: `{"token": "..."}`. Closes and returns
    False on any failure (timeout, malformed, missing, wrong)."""
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=timeout)
        data = json.loads(raw)
    except (asyncio.TimeoutError, json.JSONDecodeError, WebSocketDisconnect):
        await _reject(ws)
        return False
    if not _matches(data.get("token")):
        await _reject(ws)
        return False
    return True


async def _reject(ws: WebSocket) -> None:
    try:
        await ws.send_json({"type": "error", "text": "Authentication failed."})
        await ws.close(code=4401)
    except Exception:
        pass
