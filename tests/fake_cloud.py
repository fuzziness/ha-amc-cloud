"""A fake AMC cloud: a local WebSocket server speaking the cloud protocol."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import copy
import json
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web
from aiohttp.test_utils import TestServer

FIXTURES = Path(__file__).parent / "fixtures"
CENTRAL_ID = "0123456789ABCDEF0123456789ABCDEF"
EMAIL = "user@example.com"
PASSWORD = "secret"
CENTRAL_USERNAME = "central-user"
CENTRAL_PASSWORD = "central-password"
TOKEN = "SESSION-TOKEN"


async def eventually(condition: Callable[[], bool], limit: float = 3) -> None:
    """Wait for an observable change in the local client or integration."""
    async with asyncio.timeout(limit):
        while not condition():
            await asyncio.sleep(0.01)


def load_fixture(version: int, name: str) -> dict[str, Any]:
    """Load a JSON fixture of a protocol version."""
    fixture = json.loads((FIXTURES / f"v{version}" / name).read_text(encoding="utf-8"))
    assert isinstance(fixture, dict)
    return fixture


def central_document(version: int = 1, name: str = "get_states_full.json") -> dict[str, Any]:
    """Return the raw central document of a getStates fixture."""
    central = load_fixture(version, name)["centrals"][CENTRAL_ID]
    assert isinstance(central, dict)
    return central


class FakeAmcCloud:
    """Answer like the cloud does; tests tweak the attributes to misbehave."""

    def __init__(self) -> None:
        self.central = central_document()
        self.login_status = "Logged"
        self.central_status: tuple[int, str] | None = None
        self.please_login_once = False
        self.bare_states_once = False
        self.hold_states = False
        self.received: list[dict[str, Any]] = []
        self.logins = 0
        self.connections: list[web.WebSocketResponse] = []
        self.server: TestServer | None = None

    @property
    def url(self) -> str:
        assert self.server is not None
        return str(self.server.make_url("/ws/client"))

    async def start(self) -> None:
        app = web.Application()
        app.router.add_get("/ws/client", self._handle)
        self.server = TestServer(app)
        await self.server.start_server()

    async def stop(self) -> None:
        await self.drop()
        if self.server is not None:
            await self.server.close()

    async def drop(self) -> None:
        """Close every connection from the server side."""
        for ws in list(self.connections):
            await ws.close()

    async def push(self, message: dict[str, Any]) -> None:
        for ws in list(self.connections):
            await ws.send_json(message)

    async def push_states(self) -> None:
        """Push the whole state, as the cloud does on every change (X412/3.73)."""
        await self.push(
            {
                "command": "getStates",
                "status": "ok",
                "layout": None,
                "centrals": {CENTRAL_ID: copy.deepcopy(self.central)},
            }
        )

    async def push_patch(self, *operations: dict[str, Any]) -> None:
        await self.push({"command": "applyPatch", "patch": list(operations)})

    def sent(self, command: str) -> list[dict[str, Any]]:
        return [m for m in self.received if m.get("command") == command]

    async def wait_for(self, command: str, count: int = 1, limit: float = 5) -> None:
        await eventually(lambda: len(self.sent(command)) >= count, limit)

    async def _handle(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.connections.append(ws)
        logged = False
        try:
            async for message in ws:
                if message.type is not WSMsgType.TEXT:
                    continue
                data = json.loads(message.data)
                self.received.append(data)
                command = data.get("command")
                if command == "loginUser":
                    self.logins += 1
                    logged = await self._login(ws, data)
                elif command == "setStates" and logged:
                    await self._set_states(data)
                elif command == "getStates":
                    if not logged or self.please_login_once:
                        self.please_login_once = False
                        logged = False
                        await ws.send_json(
                            {
                                "command": "getStates",
                                "status": "error",
                                "message": "not logged, please login",
                            }
                        )
                        continue
                    if not self.hold_states:
                        await self._states(ws, data)
        finally:
            self.connections.remove(ws)
        return ws

    async def _set_states(self, data: dict[str, Any]) -> None:
        """Arm or disarm an entry; like the real cloud, ignore non-boolean states."""
        state = data.get("state")
        if not isinstance(state, bool):
            return
        for section in self.central["data"]:
            if section["index"] != data.get("group"):
                continue
            for item in section["list"]:
                if item["index"] == data.get("index"):
                    item["states"]["bit_on"] = int(state)
        await self.push_states()

    async def _login(self, ws: web.WebSocketResponse, data: dict[str, Any]) -> bool:
        credentials = data.get("data") or {}
        if self.login_status != "Logged":
            await ws.send_json({"command": "loginUser", "status": self.login_status})
            return False
        if credentials != {"email": EMAIL, "password": PASSWORD}:
            await ws.send_json({"command": "loginUser", "status": "User not found"})
            return False
        await ws.send_json(
            {
                "command": "loginUser",
                "user": {"email": EMAIL, "token": TOKEN, "userState": "confirmed"},
                "token": None,
                "status": "Logged",
            }
        )
        return True

    async def _states(self, ws: web.WebSocketResponse, data: dict[str, Any]) -> None:
        requested = data["centrals"][0]
        if requested["centralID"] != CENTRAL_ID:
            central: dict[str, Any] = {"statusID": -1, "status": "not available"}
            status = "ko"
        elif (requested["centralUsername"], requested["centralPassword"]) != (
            CENTRAL_USERNAME,
            CENTRAL_PASSWORD,
        ):
            central = {
                "amcProtoVer": 1,
                "realName": "Home",
                "statusID": 0,
                "status": "wrong login X412/3.73",
            }
            status = "ok"
        elif self.central_status is not None:
            status_id, text = self.central_status
            central = {"statusID": status_id, "status": text}
            status = "ko" if status_id < 0 else "ok"
        else:
            central = copy.deepcopy(self.central)
            if data.get("layout") == "list":
                central.pop("data", None)
            status = "ok"
        if self.bare_states_once:
            self.bare_states_once = False
            await ws.send_json({CENTRAL_ID: central})
            return
        await ws.send_json(
            {
                "command": "getStates",
                "status": status,
                "layout": data.get("layout"),
                "centrals": {requested["centralID"]: central},
            }
        )
