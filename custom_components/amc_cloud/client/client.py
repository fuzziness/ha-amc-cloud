"""Facade of the library: one central, kept connected and up to date.

``AmcCloudClient`` owns the reconnection policy and the raw central document.
It asks the protocol adapter of the central's version to turn that document
into a :class:`CentralSnapshot` and to shape commands, so nothing here depends
on a specific protocol version.
"""

import asyncio
from collections.abc import Callable, Mapping
import contextlib
from dataclasses import dataclass
import logging
import math
import random
from typing import Any

import aiohttp

from .const import (
    CENTRAL_STATUS_WORKING,
    CMD_APPLY_PATCH,
    CMD_CHECK_CENTRALS,
    CMD_GET_STATES,
    CMD_SET_STATES,
    HEARTBEAT_SECONDS,
    LAYOUT_LIST,
    MESSAGE_PLEASE_LOGIN,
    RECONNECT_MAX_SECONDS,
    RECONNECT_MIN_SECONDS,
    RELOGIN_GUARD_SECONDS,
    RESPONSE_TIMEOUT_SECONDS,
    RESYNC_INTERVAL_SECONDS,
    STATUS_ERROR,
    STATUS_KO,
    WRONG_LOGIN_PREFIX,
    WS_URL,
)
from .errors import (
    AmcAuthError,
    AmcCentralAuthError,
    AmcCentralNotFoundError,
    AmcCentralUnavailableError,
    AmcCommandError,
    AmcConnectionError,
    AmcError,
    AmcProtocolError,
    AmcRateLimitedError,
    UnsupportedProtocolError,
)
from .models import CentralCredentials, CentralSnapshot, Target, UserAuth, WholeCentral
from .patch import apply_patch
from .protocols import Capabilities, CentralProtocol, get_protocol, protocol_version
from .session import AmcCloudSession, TraceHook

_LOGGER = logging.getLogger(__name__)

type Listener = Callable[[], None]


@dataclass(frozen=True, slots=True)
class Timings:
    """Timeouts and intervals; tests use shorter ones."""

    heartbeat: float | None = HEARTBEAT_SECONDS
    response_timeout: float = RESPONSE_TIMEOUT_SECONDS
    resync_interval: float = RESYNC_INTERVAL_SECONDS
    unavailable_retry: float = 60.0
    reconnect_min: float = RECONNECT_MIN_SECONDS
    reconnect_max: float = RECONNECT_MAX_SECONDS
    central_auth_retry: float = 60.0
    relogin_guard: float = RELOGIN_GUARD_SECONDS
    central_auth_retries: int = 5
    disconnect_grace: float = 12.0


class _PleaseLoginError(AmcProtocolError):
    """The cloud forgot the session token."""


class AmcCloudClient:
    """Keep one central connected through the AMC cloud."""

    def __init__(
        self,
        websession: aiohttp.ClientSession,
        email: str,
        password: str,
        central: CentralCredentials,
        *,
        url: str = WS_URL,
        timings: Timings | None = None,
        trace: TraceHook | None = None,
    ) -> None:
        """Prepare the client; nothing happens until :meth:`connect`."""
        self._websession = websession
        self._trace = trace
        self._email = email
        self._password = password
        self._central = central
        self._url = url
        self._timings = timings or Timings()
        self._raw: dict[str, Any] | None = None
        self._protocol: CentralProtocol | None = None
        self._snapshot: CentralSnapshot | None = None
        self._session: AmcCloudSession | None = None
        self._connected = False
        self._grace_timer: asyncio.TimerHandle | None = None
        self._listeners: list[Listener] = []
        self._closing = asyncio.Event()
        self._wake = asyncio.Event()
        self._refresh_lock = asyncio.Lock()
        self._refresh_task: asyncio.Task[None] | None = None
        self._last_login = -math.inf
        self._login_retry_at = -math.inf
        self._worked = False
        self._central_auth_failures = 0
        self._reconnect_attempts = 0

    # -- State ---------------------------------------------------------------

    @property
    def central_id(self) -> str:
        """Return the id of the central."""
        return self._central.central_id

    @property
    def snapshot(self) -> CentralSnapshot | None:
        """Return the latest known state, or None before the first load."""
        return self._snapshot

    @property
    def capabilities(self) -> Capabilities | None:
        """Return what the central's protocol version supports."""
        return self._protocol.capabilities if self._protocol else None

    @property
    def connected(self) -> bool:
        """Return True only with confirmed state on the current session."""
        return self._connected

    @property
    def available(self) -> bool:
        """Keep the last snapshot available during a brief transport outage."""
        return self._connected or self._grace_timer is not None

    def add_listener(self, listener: Listener) -> Callable[[], None]:
        """Call ``listener`` on changes to state, connectivity or availability."""
        self._listeners.append(listener)

        def remove() -> None:
            with contextlib.suppress(ValueError):
                self._listeners.remove(listener)

        return remove

    # -- Lifecycle -----------------------------------------------------------

    async def connect(self) -> CentralSnapshot:
        """Connect, log in and load the full state of the central.

        Raises AmcAuthError, AmcRateLimitedError, AmcCentralAuthError,
        AmcCentralUnavailableError, AmcCentralNotFoundError,
        UnsupportedProtocolError or AmcConnectionError.
        """
        if self._session is not None and self._session.closed:
            await self._drop_session()
        if self._session is not None:
            if not self._connected or self._snapshot is None:
                raise AmcConnectionError("no confirmed central state")
            return self._snapshot
        # A re-login during refresh can be throttled on the previous socket.
        if (remaining := self._login_retry_at - asyncio.get_running_loop().time()) > 0:
            raise AmcRateLimitedError("login rate limited", retry_after=remaining)
        session = AmcCloudSession(
            self._websession,
            self._handle_message,
            url=self._url,
            heartbeat=self._timings.heartbeat,
            response_timeout=self._timings.response_timeout,
            trace=self._trace,
        )
        await session.open()
        try:
            await self._login(session)
            if self._closing.is_set():
                raise AmcConnectionError("client closed during login")
            self._session = session
            await self._load_states(session)
        except BaseException as err:
            self._session = None
            if not isinstance(err, AmcConnectionError):
                self._set_connected(False, log=False)
            await session.close()
            raise
        self._worked = True
        self._central_auth_failures = 0
        self._reconnect_attempts = 0
        assert self._snapshot is not None
        return self._snapshot

    async def run(self) -> None:
        """Stay connected until :meth:`close`: reconnect, resync, retry.

        Returns when closed. Raises AmcAuthError, AmcCentralAuthError or
        UnsupportedProtocolError when only the user can fix the problem.
        """
        while not self._closing.is_set():
            session = self._session
            if session is None or session.closed:
                delay = await self._reconnect()
                if delay is not None:
                    await self._sleep(delay)
                continue
            self._wake.clear()
            interval = (
                self._timings.resync_interval
                if self._connected
                else self._timings.unavailable_retry
            )
            if await self._wait_closed(session, interval):
                continue
            if self._wake.is_set():
                continue
            try:
                await self.refresh()
            except AmcCentralUnavailableError:
                continue
            except AmcError as err:
                _LOGGER.debug("Refresh failed, reconnecting: %s", err)
                await session.close()

    async def close(self) -> None:
        """Disconnect and stop :meth:`run`."""
        self._closing.set()
        if self._refresh_task is not None and not self._refresh_task.done():
            self._refresh_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._refresh_task
        await self._drop_session()

    async def refresh(self) -> None:
        """Reload the full state of the central now."""
        session = self._session
        if session is None or session.closed:
            raise AmcConnectionError("not connected to the AMC cloud")
        async with self._refresh_lock:
            await self._load_states(session)

    # -- Commands ------------------------------------------------------------

    async def arm(self, target: Target, auth: UserAuth | None = None) -> None:
        """Arm a group, an area or the whole central."""
        await self._set_state(target, arm=True, auth=auth)

    async def disarm(self, target: Target, auth: UserAuth | None = None) -> None:
        """Disarm a group, an area or the whole central."""
        await self._set_state(target, arm=False, auth=auth)

    async def _set_state(self, target: Target, *, arm: bool, auth: UserAuth | None) -> None:
        session = self._session
        protocol = self._protocol
        if session is None or session.closed or protocol is None or not self._connected:
            raise AmcConnectionError("the central is not connected")
        capabilities = protocol.capabilities
        if capabilities.requires_user_pin and auth is None:
            raise AmcCommandError("this central needs a user PIN")
        if isinstance(target, WholeCentral) and not capabilities.whole_central_command:
            raise AmcCommandError("this central cannot be armed as a whole")
        await session.send(
            {
                "command": CMD_SET_STATES,
                "token": session.token,
                "centralID": self._central.central_id,
                "centralUsername": self._central.username,
                "centralPassword": self._central.password,
                **protocol.set_state_fields(target, arm=arm, auth=auth),
            }
        )

    # -- Internals -----------------------------------------------------------

    async def _login(self, session: AmcCloudSession) -> None:
        loop = asyncio.get_running_loop()
        self._last_login = loop.time()
        try:
            await session.login(self._email, self._password)
        except AmcRateLimitedError as err:
            self._login_retry_at = loop.time() + err.retry_after
            raise

    async def _load_states(self, session: AmcCloudSession) -> None:
        try:
            await session.get_states([self._central])
        except _PleaseLoginError:
            elapsed = asyncio.get_running_loop().time() - self._last_login
            if elapsed < self._timings.relogin_guard:
                raise AmcConnectionError("the cloud keeps asking to log in again") from None
            await self._login(session)
            await session.get_states([self._central])

    def _ingest_states(self, reply: Mapping[str, Any]) -> None:
        status = reply.get("status")
        if status == STATUS_ERROR:
            if reply.get("message") == MESSAGE_PLEASE_LOGIN:
                raise _PleaseLoginError(MESSAGE_PLEASE_LOGIN)
            raise AmcProtocolError("getStates failed")
        centrals = reply.get("centrals")
        raw = centrals.get(self.central_id) if isinstance(centrals, Mapping) else None
        if not isinstance(raw, dict):
            raise AmcCentralNotFoundError("the cloud did not return the central")
        text = str(raw.get("status") or "")
        status_id = raw.get("statusID")
        if text.lower().startswith(WRONG_LOGIN_PREFIX):
            raise AmcCentralAuthError("central login rejected")
        if status == STATUS_KO or status_id != CENTRAL_STATUS_WORKING:
            raise AmcCentralUnavailableError("central is not working")
        if reply.get("layout") == LAYOUT_LIST:
            if self._raw is None:
                raise AmcProtocolError("received a summary before the full central state")
            raw = {**self._raw, **{key: value for key, value in raw.items() if key != "data"}}
        protocol = get_protocol(protocol_version(raw))
        try:
            snapshot = protocol.parse(self.central_id, raw)
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise AmcProtocolError("cannot read the central state") from err
        if not snapshot.partitions:
            raise AmcProtocolError("central has no readable partitions")
        self._raw = raw
        self._protocol = protocol
        changed = snapshot != self._snapshot
        if changed:
            self._snapshot = snapshot
        if not self._connected and reply.get("layout") != LAYOUT_LIST:
            self._set_connected(True, log=self._worked)
        elif changed:
            self._notify()

    def _handle_message(self, message: dict[str, Any]) -> None:
        if self._session is None:
            return
        command = message.get("command")
        if command == CMD_APPLY_PATCH:
            self._apply_patch(message.get("patch"))
        elif command == CMD_CHECK_CENTRALS:
            self._schedule_refresh()
        elif command == CMD_GET_STATES:
            try:
                self._ingest_states(message)
            except AmcError as err:
                self._invalidate(
                    refresh=isinstance(err, (AmcProtocolError, UnsupportedProtocolError))
                )
                raise
        else:
            _LOGGER.debug("Ignoring push %s", command)

    def _apply_patch(self, operations: Any) -> None:
        if self._raw is None or not self._connected:
            return
        document = {"centrals": {self.central_id: self._raw}}
        if not isinstance(operations, list) or apply_patch(document, operations):
            self._invalidate(refresh=True)
            return
        try:
            self._ingest_states(document)
        except AmcError:
            self._invalidate(refresh=True)

    def _invalidate(self, *, refresh: bool) -> None:
        was_connected = self._connected
        self._raw = None
        self._set_connected(False, "no confirmed central state")
        if was_connected and refresh:
            self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        if self._closing.is_set() or (self._refresh_task and not self._refresh_task.done()):
            return
        self._refresh_task = asyncio.get_running_loop().create_task(
            self._background_refresh(), name="amc_cloud refresh"
        )

    async def _background_refresh(self) -> None:
        try:
            await self.refresh()
        except AmcCentralUnavailableError:
            pass
        except AmcError as err:
            _LOGGER.debug("Background refresh failed: %s", err)
            if self._session is not None:
                await self._session.close()

    async def _reconnect(self) -> float | None:
        """Try to connect once; return the delay before the next try, if any."""
        try:
            await self.connect()
        except AmcAuthError, UnsupportedProtocolError:
            raise
        except AmcRateLimitedError as err:
            _LOGGER.warning("The AMC cloud is rate limiting logins, retrying later")
            return err.retry_after
        except AmcCentralAuthError:
            self._central_auth_failures += 1
            retries = self._timings.central_auth_retries
            if not self._worked or self._central_auth_failures >= retries:
                raise
            return max(self._timings.central_auth_retry, self._backoff())
        except AmcError as err:
            _LOGGER.debug("Reconnect failed: %s", err)
            return self._backoff()
        return None

    def _backoff(self) -> float:
        timings = self._timings
        delay = min(
            timings.reconnect_max, math.ldexp(timings.reconnect_min, self._reconnect_attempts)
        )
        self._reconnect_attempts = min(self._reconnect_attempts + 1, 16)
        return delay * random.uniform(0.8, 1.2)

    async def _drop_session(self) -> None:
        self._raw = None
        session, self._session = self._session, None
        grace = self._timings.disconnect_grace
        if self._closing.is_set():
            self._set_connected(False, log=False)
        elif self._connected and grace > 0:
            # Start once per outage, independent of login attempts and backoff.
            self._connected = False
            self._grace_timer = asyncio.get_running_loop().call_later(
                grace, self._set_connected, False, "connection lost"
            )
            self._notify()
        elif self._connected:
            self._set_connected(False, "connection lost")
        if session is not None:
            await session.close()

    async def _sleep(self, delay: float) -> None:
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(delay):
                await self._closing.wait()

    async def _wait_closed(self, session: AmcCloudSession, delay: float) -> bool:
        """Wait up to ``delay`` seconds, or until woken.

        Return True if the session or the client closed meanwhile.
        """
        closed = asyncio.ensure_future(session.wait_closed())
        closing = asyncio.ensure_future(self._closing.wait())
        woken = asyncio.ensure_future(self._wake.wait())
        waiters = {closed, closing, woken}
        try:
            await asyncio.wait(waiters, timeout=delay, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for waiter in waiters:
                waiter.cancel()
            await asyncio.gather(*waiters, return_exceptions=True)
        return session.closed or self._closing.is_set()

    def _set_connected(self, connected: bool, reason: str = "", *, log: bool = True) -> None:
        """End any grace period on resync, invalid state, timeout or shutdown."""
        was_available = self.available
        if self._grace_timer is not None:
            self._grace_timer.cancel()
            self._grace_timer = None
        elif self._connected == connected:
            return
        self._connected = connected
        self._wake.set()
        if log and connected and not was_available:
            _LOGGER.info("Central is reachable again")
        elif log and not connected:
            _LOGGER.warning("Central is unavailable: %s", reason)
        self._notify()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Error in a state listener")


async def validate_account(
    websession: aiohttp.ClientSession,
    email: str,
    password: str,
    *,
    url: str = WS_URL,
    timings: Timings | None = None,
) -> None:
    """Log in once and disconnect.

    Raises AmcAuthError, AmcRateLimitedError or AmcConnectionError.
    """
    session = AmcCloudSession(
        websession,
        lambda message: None,
        url=url,
        heartbeat=None,
        response_timeout=(timings or Timings()).response_timeout,
    )
    await session.open()
    try:
        await session.login(email, password)
    finally:
        await session.close()
