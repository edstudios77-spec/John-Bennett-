"""WebSocket endpoint: authenticate, subscribe to channels, receive events.

Protocol (JSON text frames)
  client → {"type": "auth", "token": "<access token>"}        first frame, within WS_AUTH_TIMEOUT_SECONDS
  server → {"type": "welcome", "user": {...}, "channels": [...]}
  client → {"type": "subscribe", "channels": ["quotes:EURUSD", "notifications"]}
  server → {"type": "subscribed", "channels": [...]}
  client → {"type": "unsubscribe", "channels": [...]}
  client → {"type": "ping"}                                   server → {"type": "pong"}
  client → {"type": "auth", "token": "<new token>"}           extends the session before the old token expires
  server → {"type": "event", "channel": "...", "data": {...}, "ts": "..."}
  server → {"type": "error", "code": "...", "message": "..."}

The token travels in a message, not the URL, so it never appears in access logs.
Close codes: 4401 unauthenticated / token expired, 4403 origin not allowed, 4408 auth timeout.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from backend.core.errors import AuthenticationError
from backend.core.timeutil import utcnow
from backend.websocket.manager import PUBLIC_CHANNELS, QUOTE_PREFIX, USER_CHANNELS, Connection

router = APIRouter()
logger = logging.getLogger("backend.ws")


def _err(code: str, message: str) -> dict:
    return {"type": "error", "code": code, "message": message}


async def _authenticate(services, token) -> tuple:
    if not isinstance(token, str) or not token:
        raise AuthenticationError("Missing token")
    user, claims = await run_in_threadpool(services.auth.authenticate, token)
    return user, datetime.fromtimestamp(claims["exp"], timezone.utc)


def _valid_channel(services, channel: str) -> bool:
    if channel in PUBLIC_CHANNELS or channel in USER_CHANNELS:
        return True
    if channel.startswith(QUOTE_PREFIX):
        return services.provider.get_symbol(channel[len(QUOTE_PREFIX):]) is not None
    return False


async def _sender(ws: WebSocket, conn: Connection) -> None:
    while True:
        try:
            message = await asyncio.wait_for(conn.queue.get(), timeout=1.0)
        except TimeoutError:
            message = None
        if conn.token_expires <= utcnow():
            await ws.send_json(_err("TOKEN_EXPIRED", "Access token expired; reconnect with a fresh token"))
            await ws.close(code=4401)
            return
        if message is not None:
            await ws.send_json(message)


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    services = ws.app.state.services
    settings = services.settings
    manager = services.events

    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origin_list:
        await ws.close(code=4403)
        return
    await ws.accept()

    try:
        first = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=settings.ws_auth_timeout_seconds))
        if not isinstance(first, dict) or first.get("type") != "auth":
            raise AuthenticationError("First message must be {\"type\": \"auth\", \"token\": ...}")
        user, expires = await _authenticate(services, first.get("token"))
    except TimeoutError:
        await ws.send_json(_err("AUTH_TIMEOUT", "Authenticate within the time limit"))
        await ws.close(code=4408)
        return
    except (AuthenticationError, json.JSONDecodeError) as e:
        await ws.send_json(_err("UNAUTHENTICATED", getattr(e, "message", "Invalid message")))
        await ws.close(code=4401)
        return
    except WebSocketDisconnect:
        return

    conn = Connection(websocket=ws, user_id=user.id, role=user.role.value, token_expires=expires)
    manager.register(conn)
    send = lambda msg: manager._enqueue(conn, msg)  # noqa: E731  all writes go through the sender task
    send({"type": "welcome", "user": {"id": user.id, "role": user.role.value},
          "channels": sorted(PUBLIC_CHANNELS | USER_CHANNELS) + [f"{QUOTE_PREFIX}<SYMBOL>"],
          "data_source": services.provider.source.value if hasattr(services.provider.source, "value") else services.provider.source})
    sender = asyncio.create_task(_sender(ws, conn))
    try:
        while True:
            receive = asyncio.create_task(ws.receive_text())
            done, _ = await asyncio.wait({receive, sender}, return_when=asyncio.FIRST_COMPLETED)
            if sender in done:  # the sender closed the socket (token expired)
                receive.cancel()
                break
            try:
                msg = json.loads(receive.result())
                if not isinstance(msg, dict):
                    raise ValueError
            except (ValueError, json.JSONDecodeError):
                send(_err("BAD_MESSAGE", "Messages must be JSON objects"))
                continue
            kind = msg.get("type")
            if kind == "ping":
                send({"type": "pong"})
            elif kind in ("subscribe", "unsubscribe"):
                channels = msg.get("channels")
                if not isinstance(channels, list) or not all(isinstance(c, str) for c in channels):
                    send(_err("BAD_MESSAGE", "channels must be a list of strings"))
                    continue
                if kind == "subscribe":
                    bad = [c for c in channels if not _valid_channel(services, c)]
                    if bad:
                        send(_err("UNKNOWN_CHANNEL", f"Unknown channel(s): {', '.join(bad[:5])}"))
                        continue
                    if len(conn.subscriptions | set(channels)) > settings.ws_max_subscriptions:
                        send(_err("TOO_MANY_SUBSCRIPTIONS", f"At most {settings.ws_max_subscriptions} channels"))
                        continue
                    conn.subscriptions |= set(channels)
                else:
                    conn.subscriptions -= set(channels)
                send({"type": "subscribed", "channels": sorted(conn.subscriptions)})
            elif kind == "auth":
                try:
                    new_user, expires = await _authenticate(services, msg.get("token"))
                    if new_user.id != conn.user_id:
                        raise AuthenticationError("Token belongs to another user")
                    conn.token_expires = expires
                    send({"type": "reauthenticated", "expires_at": expires.isoformat()})
                except AuthenticationError as e:
                    send(_err("UNAUTHENTICATED", e.message))
            else:
                send(_err("BAD_MESSAGE", f"Unknown message type: {kind!r}"))
    except WebSocketDisconnect:
        pass
    finally:
        manager.unregister(conn)
        sender.cancel()


async def run_ticker(services, interval: float) -> None:
    """Publishes quotes for subscribed symbols, and the account summary every ~5 s."""
    manager = services.events
    every = max(1, round(5 / interval))
    n = 0
    while True:
        await asyncio.sleep(interval)
        n += 1
        try:
            for symbol in manager.subscribed_symbols():
                q = services.provider.get_quote(symbol)
                manager.publish(f"{QUOTE_PREFIX}{symbol}", {**q.model_dump(mode="json"), "source": services.provider.source})
            if n % every == 0 and manager.has_subscribers("account"):
                acc = await run_in_threadpool(services.provider.account_info)
                manager.publish("account", acc.model_dump(mode="json"))
        except Exception:  # keep ticking; log once per failure
            logger.exception("Ticker iteration failed")
