"""One WebSocket connection to the AMC cloud, from open to close.

The session knows the cloud envelope (commands, replies, pushes) but nothing
about the layout of a central: that belongs to the protocol adapters.
Replies carry no request id, only the command name, so at most one request
per command is in flight at any time.
"""

import asyncio
from collections.abc import Callable, Mapping
import contextlib
import json
import logging
import re
from typing import Any

import aiohttp

from .const import (
    CMD_GET_STATES,
    CMD_LOGIN,
    HEARTBEAT_SECONDS,
    RATE_LIMIT_BACKOFF_SECONDS,
    RESPONSE_TIMEOUT_SECONDS,
    STATUS_LOGGED,
    TOO_MANY_REQUESTS,
    WS_URL,
)
from .errors import AmcAuthError, AmcConnectionError, AmcProtocolError, AmcRateLimitedError
from .models import CentralCredentials

_LOGGER = logging.getLogger(__name__)

_CENTRAL_ID = re.compile(r"^[0-9A-Fa-f]{32}$")
_SENSITIVE_KEYS = frozenset(
    {
        "token",
        "password",
        "email",
        "centralPassword",
        "centralUsername",
        "userPIN",
        "pin",
        "regCode",
        "random",
        "deviceToken",
    }
)

type PushHandler = Callable[[dict[str, Any]], None]
type TraceHook = Callable[[str, dict[str, Any]], None]


def redact(value: Any) -> Any:
    """Return a copy of a message safe to log: secrets and central ids hidden."""
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if key in _SENSITIVE_KEYS:
                result[key] = "**REDACTED**"
            elif isinstance(key, str) and _CENTRAL_ID.match(key):
                result["**CENTRAL**"] = redact(item)
            else:
                result[key] = redact(item)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str) and _CENTRAL_ID.match(value):
        return "**REDACTED**"
    return value


def normalize_message(data: Any) -> dict[str, Any] | None:
    """Return the message as a command envelope, or None if it is not one.

    The cloud sometimes sends a getStates reply without its envelope, just
    ``{<centralID>: {...}}`` (observed by vermut/ha_amc_alarm): wrap it.
    """
    if not isinstance(data, dict):
        return None
    if "command" in data:
        return data
    if data and all(
        isinstance(key, str) and _CENTRAL_ID.match(key) and isinstance(value, dict)
        for key, value in data.items()
    ):
        return {"command": CMD_GET_STATES, "status": "ok", "layout": None, "centrals": data}
    return None


class AmcCloudSession:
    """A single cloud connection; create a new one to reconnect."""

    def __init__(
        self,
        websession: aiohttp.ClientSession,
        on_push: PushHandler,
        *,
        url: str = WS_URL,
        heartbeat: float | None = HEARTBEAT_SECONDS,
        response_timeout: float = RESPONSE_TIMEOUT_SECONDS,
        trace: TraceHook | None = None,
    ) -> None:
        """Prepare the session; call :meth:`open` to connect.

        ``trace`` receives every message, unredacted, with its direction
        ("in" or "out"): meant for local protocol captures only.
        """
        self._websession = websession
        self._trace = trace
        self._on_push = on_push
        self._url = url
        self._heartbeat = heartbeat
        self._response_timeout = response_timeout
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader: asyncio.Task[None] | None = None
        self._waiters: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.token: str | None = None

    @property
    def closed(self) -> bool:
        """Return True once the connection is gone."""
        return self._reader is None or self._reader.done()

    async def open(self) -> None:
        """Connect the WebSocket and start reading."""
        try:
            self._ws = await self._websession.ws_connect(
                self._url, heartbeat=self._heartbeat, autoping=True
            )
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise AmcConnectionError(f"cannot connect to the AMC cloud: {err}") from err
        self._reader = asyncio.create_task(self._read_loop(), name="amc_cloud reader")

    async def wait_closed(self) -> None:
        """Wait until the connection is gone."""
        if self._reader is not None:
            await asyncio.shield(self._reader)

    async def close(self) -> None:
        """Close the connection and stop reading."""
        if self._ws is not None and not self._ws.closed:
            with contextlib.suppress(aiohttp.ClientError, OSError):
                await self._ws.close()
        if self._reader is not None and not self._reader.done():
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader

    async def login(self, email: str, password: str) -> str:
        """Log the account in; return and remember the session token."""
        reply = await self.request(
            {"command": CMD_LOGIN, "data": {"email": email, "password": password}}
        )
        status = str(reply.get("status") or "")
        user = reply.get("user")
        token = user.get("token") if isinstance(user, Mapping) else None
        if status == STATUS_LOGGED and isinstance(token, str) and token:
            self.token = token
            return token
        if TOO_MANY_REQUESTS in status.lower():
            raise AmcRateLimitedError(status, retry_after=RATE_LIMIT_BACKOFF_SECONDS)
        raise AmcAuthError(status or "login rejected")

    async def get_states(
        self, centrals: list[CentralCredentials], layout: str | None = None
    ) -> dict[str, Any]:
        """Ask for the state of ``centrals`` and return the raw reply."""
        return await self.request(
            {
                "command": CMD_GET_STATES,
                "token": self.token,
                "layout": layout,
                "centrals": [
                    {
                        "centralID": central.central_id,
                        "centralUsername": central.username,
                        "centralPassword": central.password,
                    }
                    for central in centrals
                ],
            }
        )

    async def request(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send a command and wait for the reply with the same command name."""
        command = str(payload["command"])
        lock = self._locks.setdefault(command, asyncio.Lock())
        async with lock:
            future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
            self._waiters[command] = future
            try:
                await self.send(payload)
                async with asyncio.timeout(self._response_timeout):
                    return await future
            except TimeoutError as err:
                raise AmcConnectionError(f"no reply to {command}") from err
            finally:
                self._waiters.pop(command, None)

    async def send(self, payload: dict[str, Any]) -> None:
        """Send a command without waiting for a reply."""
        if self._ws is None or self._ws.closed or self.closed:
            raise AmcConnectionError("not connected to the AMC cloud")
        _LOGGER.debug("Sending %s", redact(payload))
        if self._trace is not None:
            self._trace("out", payload)
        try:
            await self._ws.send_str(json.dumps(payload))
        except (aiohttp.ClientError, OSError, RuntimeError) as err:
            raise AmcConnectionError(f"cannot send {payload.get('command')}: {err}") from err

    async def _read_loop(self) -> None:
        assert self._ws is not None
        reason: AmcConnectionError = AmcConnectionError("connection closed by the AMC cloud")
        try:
            async for message in self._ws:
                if message.type is aiohttp.WSMsgType.TEXT:
                    self._handle_text(message.data)
                elif message.type is aiohttp.WSMsgType.ERROR:
                    reason = AmcConnectionError(f"connection error: {self._ws.exception()}")
                    break
        except (aiohttp.ClientError, OSError) as err:
            reason = AmcConnectionError(f"connection error: {err}")
        finally:
            for future in self._waiters.values():
                if not future.done():
                    future.set_exception(reason)
            _LOGGER.debug("Connection closed: %s", reason)

    def _handle_text(self, text: str) -> None:
        try:
            message = normalize_message(json.loads(text))
        except ValueError:
            message = None
        if message is None:
            _LOGGER.debug("Ignoring a message that is not a command: %.200s", text)
            return
        _LOGGER.debug("Received %s", redact(message))
        if self._trace is not None:
            self._trace("in", message)
        future = self._waiters.get(str(message.get("command")))
        if future is not None and not future.done():
            future.set_result(message)
            return
        try:
            self._on_push(message)
        except AmcProtocolError:
            _LOGGER.debug("Push could not be processed", exc_info=True)
