"""One WebSocket connection to the AMC cloud, from open to close.

The session knows the cloud envelope (commands, replies, pushes) but nothing
about the layout of a central: that belongs to the protocol adapters.
Replies carry no request id, only the command name, so at most one request
per command is in flight at any time.
"""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Mapping
import contextlib
from contextvars import ContextVar
import json
import logging
import re
from types import SimpleNamespace
from typing import Any

import aiohttp

from .const import (
    CMD_APPLY_PATCH,
    CMD_CHECK_CENTRALS,
    CMD_GET_STATES,
    CMD_LOGIN,
    CMD_SET_STATES,
    HEARTBEAT_SECONDS,
    RATE_LIMIT_BACKOFF_SECONDS,
    RESPONSE_TIMEOUT_SECONDS,
    STATUS_LOGGED,
    TOO_MANY_REQUESTS,
    WS_URL,
)
from .errors import AmcAuthError, AmcConnectionError, AmcError, AmcRateLimitedError
from .models import CentralCredentials

_LOGGER = logging.getLogger(__name__)

_CENTRAL_ID = re.compile(r"^[0-9A-Fa-f]{32}$")
_COMMANDS = (CMD_LOGIN, CMD_GET_STATES, CMD_SET_STATES, CMD_CHECK_CENTRALS, CMD_APPLY_PATCH)

type MessageHandler = Callable[[dict[str, Any]], None]
type TraceHook = Callable[[str, dict[str, Any]], None]


# ws_connect has no per-request redirect option. The session may be shared
# with other integrations, so apply the trace only during an AMC handshake.
_AMC_HANDSHAKE = ContextVar("amc_handshake", default=False)


async def _reject_redirect(
    session: aiohttp.ClientSession,
    context: SimpleNamespace,
    params: aiohttp.TraceRequestRedirectParams,
) -> None:
    if _AMC_HANDSHAKE.get():
        params.response.close()
        raise AmcConnectionError("redirected AMC WebSocket handshake rejected")


_REDIRECT_TRACE = aiohttp.TraceConfig()
_REDIRECT_TRACE.on_request_redirect.append(_reject_redirect)
_REDIRECT_TRACE.freeze()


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
        on_message: MessageHandler,
        *,
        on_close: Callable[[], None] | None = None,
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
        self._on_message = on_message
        self._on_close = on_close
        self._url = url
        self._heartbeat = heartbeat
        self._response_timeout = response_timeout
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader: asyncio.Task[None] | None = None
        self._waiters: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.token: str | None = None

    @property
    def closed(self) -> bool:
        """Return True once the connection is gone."""
        return self._reader is None or self._reader.done()

    async def open(self) -> None:
        """Connect the WebSocket and start reading."""
        try:
            if _REDIRECT_TRACE not in self._websession.trace_configs:
                self._websession.trace_configs.append(_REDIRECT_TRACE)
            with _AMC_HANDSHAKE.set(True):
                self._ws = await self._websession.ws_connect(
                    self._url, heartbeat=self._heartbeat, autoping=True
                )
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise AmcConnectionError(
                f"cannot connect to the AMC cloud: {type(err).__name__}"
            ) from None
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
            raise AmcRateLimitedError("login rate limited", retry_after=RATE_LIMIT_BACKOFF_SECONDS)
        raise AmcAuthError("login rejected")

    async def get_states(
        self, centrals: list[CentralCredentials], layout: str | None = None
    ) -> None:
        """Ask for state and wait until the reader has delivered it."""
        await self.request(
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
        async with self._locks[command]:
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
        _LOGGER.debug("Sending %s", payload.get("command"))
        if self._trace is not None:
            self._trace("out", payload)
        try:
            await self._ws.send_str(json.dumps(payload))
        except (aiohttp.ClientError, OSError, RuntimeError) as err:
            raise AmcConnectionError(f"cannot send command: {type(err).__name__}") from None

    async def _read_loop(self) -> None:
        assert self._ws is not None
        reason: AmcConnectionError = AmcConnectionError("connection closed by the AMC cloud")
        try:
            async for message in self._ws:
                if message.type is aiohttp.WSMsgType.TEXT:
                    self._handle_text(message.data)
                elif message.type is aiohttp.WSMsgType.ERROR:
                    reason = AmcConnectionError("WebSocket read error")
                    break
        except (aiohttp.ClientError, OSError) as err:
            reason = AmcConnectionError(f"connection error: {type(err).__name__}")
        finally:
            for future in self._waiters.values():
                if not future.done():
                    future.set_exception(reason)
            _LOGGER.debug("Connection closed: %s", reason)
            if self._on_close is not None:
                self._on_close()

    def _handle_text(self, text: str) -> None:
        try:
            message = normalize_message(json.loads(text))
        except ValueError:
            message = None
        if message is None:
            _LOGGER.debug("Ignoring a message that is not a command")
            return
        if self._trace is not None:
            self._trace("in", message)
        command = message["command"]
        if command not in _COMMANDS:
            _LOGGER.debug("Ignoring unknown cloud command")
            return
        _LOGGER.debug("Received %s", command)
        future = self._waiters.get(command)
        if future is not None and future.done():
            future = None
        if message["command"] == CMD_GET_STATES or future is None:
            try:
                self._on_message(message)
            except AmcError as err:
                if future is not None:
                    future.set_exception(err)
                else:
                    _LOGGER.debug("Push could not be processed: %s", err)
                return
        if future is not None:
            future.set_result(message)
