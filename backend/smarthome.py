"""Home Assistant integration — thin REST wrapper.

GET /api/states lists every entity; POST /api/services/<domain>/<service>
calls a service (turn_on, turn_off, lock, unlock, ...). A single
long-lived access token authenticates every call.

Uses a synchronous httpx.Client, not the async client brain.py uses —
plugin handlers are synchronous by contract (plugins_loader calls
handle(match, text) directly, no await), so this fits that contract
rather than requiring a wider async-plugin change for one integration.
"""
import logging
import time

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

_CACHE_TTL = 45  # seconds — avoids hammering HA on every command
_cache: dict = {"ts": 0.0, "states": []}


class HomeAssistantError(Exception):
    pass


def configured() -> bool:
    return bool(settings.ha_base_url and settings.ha_token)


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.ha_token}",
        "Content-Type": "application/json",
    }


def get_states(force: bool = False) -> list[dict]:
    now = time.time()
    if not force and _cache["states"] and now - _cache["ts"] < _CACHE_TTL:
        return _cache["states"]
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{settings.ha_base_url}/api/states", headers=_headers())
    except httpx.HTTPError as exc:
        logger.exception("Home Assistant states request failed")
        raise HomeAssistantError(str(exc)) from exc
    if resp.status_code != 200:
        raise HomeAssistantError(f"HA responded {resp.status_code}: {resp.text[:200]}")
    states = resp.json()
    _cache["ts"] = now
    _cache["states"] = states
    return states


def find_entity(name: str, domain_hint: str | None = None) -> dict | None:
    """Fuzzy-matches a spoken device name against HA's friendly_names —
    exact match first, then substring, then best word-overlap."""
    name = name.strip().lower()
    states = get_states()
    exact = None
    best, best_score = None, 0
    for s in states:
        entity_id = s.get("entity_id", "")
        if domain_hint and not entity_id.startswith(domain_hint + "."):
            continue
        friendly = (s.get("attributes") or {}).get("friendly_name") or entity_id
        low = friendly.lower()
        if name == low:
            exact = s
            break
        if name in low:
            score = len(name)
        else:
            score = len(set(name.split()) & set(low.split()))
        if score > best_score:
            best, best_score = s, score
    return exact or (best if best_score > 0 else None)


def call_service(domain: str, service: str, entity_id: str, **data) -> None:
    payload = {"entity_id": entity_id, **data}
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{settings.ha_base_url}/api/services/{domain}/{service}",
                headers=_headers(), json=payload,
            )
    except httpx.HTTPError as exc:
        logger.exception("Home Assistant service call failed (%s.%s on %s)", domain, service, entity_id)
        raise HomeAssistantError(str(exc)) from exc
    if resp.status_code not in (200, 201):
        raise HomeAssistantError(f"HA responded {resp.status_code}: {resp.text[:200]}")
    _cache["ts"] = 0.0  # invalidate — next read should reflect the change
