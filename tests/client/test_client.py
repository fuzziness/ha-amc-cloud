"""AmcCloudClient against a fake cloud."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
import contextlib
import json
import logging

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
import pytest

from custom_components.amc_cloud.client import (
    WHOLE_CENTRAL,
    AmcAuthError,
    AmcCentralAuthError,
    AmcCentralUnavailableError,
    AmcCloudClient,
    AmcConnectionError,
    AmcProtocolError,
    AmcRateLimitedError,
    ArmState,
    CentralCredentials,
    PartitionKind,
    PartitionRef,
    UnsupportedProtocolError,
)

from ..conftest import FAST
from ..fake_cloud import (
    CENTRAL_ID,
    CENTRAL_PASSWORD,
    CENTRAL_USERNAME,
    EMAIL,
    TOKEN,
    FakeAmcCloud,
)

GROUP_1 = PartitionRef(PartitionKind.GROUP, 1)
ROOT = f"/centrals/{CENTRAL_ID}"


async def eventually(condition: Callable[[], bool], limit: float = 3) -> None:
    async with asyncio.timeout(limit):
        while not condition():
            await asyncio.sleep(0.01)


@contextlib.asynccontextmanager
async def running(client: AmcCloudClient) -> AsyncIterator[asyncio.Task[None]]:
    task = asyncio.create_task(client.run())
    try:
        yield task
    finally:
        await client.close()
        await task


async def test_connect_loads_the_state(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    snapshot = await amc_client.connect()
    assert snapshot.name == "Home"
    assert amc_client.available
    assert amc_client.capabilities is not None
    assert not amc_client.capabilities.requires_user_pin
    login, states = fake_cloud.received[:2]
    assert login["data"] == {"email": EMAIL, "password": "secret"}
    assert states["token"] == TOKEN
    assert states["layout"] is None
    assert states["centrals"] == [
        {
            "centralID": CENTRAL_ID,
            "centralUsername": CENTRAL_USERNAME,
            "centralPassword": CENTRAL_PASSWORD,
        }
    ]


async def test_wrong_account(fake_cloud: FakeAmcCloud, websession: aiohttp.ClientSession) -> None:
    client = AmcCloudClient(
        websession,
        EMAIL,
        "wrong",
        CentralCredentials(CENTRAL_ID, CENTRAL_USERNAME, CENTRAL_PASSWORD),
        url=fake_cloud.url,
        timings=FAST,
    )
    with pytest.raises(AmcAuthError):
        await client.connect()
    assert not client.available


async def test_redirected_handshake_never_reaches_destination(
    socket_enabled: None, websession: aiohttp.ClientSession
) -> None:
    reached = asyncio.Event()

    async def redirect(request: web.Request) -> web.Response:
        raise web.HTTPFound("/destination")

    async def destination(request: web.Request) -> web.WebSocketResponse:
        reached.set()
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.close()
        return ws

    app = web.Application()
    app.router.add_get("/redirect", redirect)
    app.router.add_get("/destination", destination)
    async with TestServer(app) as server:
        url = str(server.make_url("/redirect"))
        client = AmcCloudClient(
            websession,
            EMAIL,
            "secret",
            CentralCredentials(CENTRAL_ID, CENTRAL_USERNAME, CENTRAL_PASSWORD),
            url=url,
            timings=FAST,
        )
        with pytest.raises(AmcConnectionError, match="redirected"):
            await client.connect()
        assert not reached.is_set()
        assert not client.available

        # Other WebSocket users of the shared session can still follow redirects.
        async with websession.ws_connect(url):
            assert reached.is_set()


async def test_rate_limited(fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient) -> None:
    fake_cloud.login_status = "too many requests"
    with pytest.raises(AmcRateLimitedError) as err:
        await amc_client.connect()
    assert err.value.retry_after > 0


async def test_wrong_central_login(
    fake_cloud: FakeAmcCloud, websession: aiohttp.ClientSession
) -> None:
    client = AmcCloudClient(
        websession,
        EMAIL,
        "secret",
        CentralCredentials(CENTRAL_ID, CENTRAL_USERNAME, "wrong"),
        url=fake_cloud.url,
        timings=FAST,
    )
    with pytest.raises(AmcCentralAuthError):
        await client.connect()


async def test_central_not_available(fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient) -> None:
    fake_cloud.central_status = (-1, "not available")
    with pytest.raises(AmcCentralUnavailableError):
        await amc_client.connect()


async def test_unsupported_protocol(fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient) -> None:
    fake_cloud.central["amcProtoVer"] = 9
    with pytest.raises(UnsupportedProtocolError) as err:
        await amc_client.connect()
    assert err.value.version == 9


async def test_relogin_when_the_cloud_forgets_the_token(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    fake_cloud.please_login_once = True
    await amc_client.connect()
    assert fake_cloud.logins == 2
    assert amc_client.available


async def test_bare_states_reply_is_accepted(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    fake_cloud.bare_states_once = True
    snapshot = await amc_client.connect()
    assert snapshot.zones


async def test_patch_updates_the_snapshot(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    changes: list[None] = []
    amc_client.add_listener(lambda: changes.append(None))
    states = {"bit_showHide": 1, "bit_on": 1, "bit_exludable": 1, "bit_armed": 0}
    await fake_cloud.push_patch(
        {"op": "replace", "path": f"{ROOT}/data/0/list/1/states", "value": states}
    )
    await eventually(lambda: bool(changes))
    snapshot = amc_client.snapshot
    assert snapshot is not None
    partition = snapshot.partition(GROUP_1)
    assert partition is not None
    assert partition.arm_state is ArmState.ARMED


async def test_full_state_push_updates_the_snapshot(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    changes: list[None] = []
    amc_client.add_listener(lambda: changes.append(None))
    fake_cloud.central["data"][2]["list"][0]["states"]["bit_opened"] = 1
    await fake_cloud.push_states()
    await eventually(lambda: bool(changes))
    snapshot = amc_client.snapshot
    assert snapshot is not None
    zone = snapshot.zone(0)
    assert zone is not None
    assert zone.open
    assert len(fake_cloud.sent("getStates")) == 1  # pushed, not requested


async def test_bad_patch_triggers_a_reload(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    await fake_cloud.push_patch({"op": "replace", "path": f"{ROOT}/data/2/list/99", "value": {}})
    await fake_cloud.wait_for("getStates", count=2)


@pytest.mark.parametrize("failure", ["missing_sections", "invalid_partition", "partial_patch"])
async def test_unconfirmed_state_blocks_commands_until_full_refresh(
    amc_client: AmcCloudClient, fake_cloud: FakeAmcCloud, failure: str
) -> None:
    before = await amc_client.connect()
    session = amc_client._session
    assert session is not None
    if failure == "partial_patch":
        message = {
            "command": "applyPatch",
            "patch": [
                {"op": "replace", "path": f"{ROOT}/realName", "value": "Partial"},
                {"op": "remove", "path": f"{ROOT}/missing"},
            ],
        }
    else:
        raw = json.loads(json.dumps(fake_cloud.central))
        if failure == "missing_sections":
            del raw["data"]
        else:
            del raw["data"][0]["list"][0]["states"]["bit_on"]
        message = {"command": "getStates", "centrals": {CENTRAL_ID: raw}}
    session._handle_text(json.dumps(message))
    assert amc_client.snapshot is before
    assert not amc_client.available
    with pytest.raises(AmcConnectionError):
        await amc_client.arm(GROUP_1)
    assert not fake_cloud.sent("setStates")
    await eventually(lambda: amc_client.available)
    assert amc_client.snapshot == before


@pytest.mark.parametrize("push", ["getStates", "applyPatch", "offline"])
async def test_refresh_preserves_the_next_frame(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, monkeypatch: pytest.MonkeyPatch, push: str
) -> None:
    await amc_client.connect()
    session = amc_client._session
    assert session is not None
    raw = {**fake_cloud.central, "realName": "Reply"}
    reply = {"command": "getStates", "centrals": {CENTRAL_ID: raw}}
    if push == "applyPatch":
        following = {
            "command": push,
            "patch": [{"op": "replace", "path": f"{ROOT}/realName", "value": "Push"}],
        }
    elif push == "getStates":
        following = {"command": push, "centrals": {CENTRAL_ID: {**raw, "realName": "Push"}}}
    else:
        following = {"command": "getStates", "centrals": {CENTRAL_ID: {"statusID": -1}}}

    async def deliver_buffered_frames(payload: object) -> None:
        session._handle_text(json.dumps(reply))
        session._handle_text(json.dumps(following))

    monkeypatch.setattr(session, "send", deliver_buffered_frames)
    await amc_client.refresh()
    assert amc_client.snapshot is not None
    assert amc_client.snapshot.name == ("Reply" if push == "offline" else "Push")
    assert amc_client.available == (push != "offline")


async def test_full_state_push_restores_availability_without_polling(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    await fake_cloud.push(
        {"command": "getStates", "status": "ko", "centrals": {CENTRAL_ID: {"statusID": -1}}}
    )
    await eventually(lambda: not amc_client.available)
    await fake_cloud.push_states()
    await eventually(lambda: amc_client.available)
    assert len(fake_cloud.sent("getStates")) == 1


async def test_initial_summary_cannot_initialize_entities(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def send_summary(ws: object, data: object) -> None:
        await fake_cloud.push(
            {"command": "getStates", "layout": "list", "centrals": {CENTRAL_ID: {"statusID": 1}}}
        )

    monkeypatch.setattr(fake_cloud, "_states", send_summary)
    with pytest.raises(AmcProtocolError, match="summary"):
        await amc_client.connect()
    assert amc_client.snapshot is None
    assert not amc_client.available


async def test_debug_logs_omit_payloads(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.amc_cloud.client.session")
    await amc_client.connect()
    await fake_cloud.push_patch(
        {"op": "replace", "path": f"{ROOT}/realName", "value": "private-marker"}
    )
    await eventually(
        lambda: amc_client.snapshot is not None and amc_client.snapshot.name == "private-marker"
    )
    assert "Received applyPatch" in caplog.text
    for private_value in (CENTRAL_ID, EMAIL, TOKEN, CENTRAL_PASSWORD, "Zone 12", "private-marker"):
        assert private_value not in caplog.text


async def test_check_centrals_triggers_a_reload(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    await fake_cloud.push({"command": "checkCentrals"})
    await fake_cloud.wait_for("getStates", count=2)


async def test_error_logs_omit_remote_text_and_panel_name(
    amc_client: AmcCloudClient, fake_cloud: FakeAmcCloud, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.amc_cloud.client")
    fake_cloud.central["realName"] = "private-panel-marker"
    await amc_client.connect()
    await fake_cloud.push({"command": "private-command-marker"})
    await fake_cloud.push(
        {"command": "getStates", "centrals": {CENTRAL_ID: {"status": "wrong login private-marker"}}}
    )
    await eventually(lambda: not amc_client.available)
    assert "private" not in caplog.text


@pytest.mark.parametrize(
    ("target", "fields"),
    [
        pytest.param(GROUP_1, {"group": 0, "index": 1, "state": True}, id="group"),
        pytest.param(WHOLE_CENTRAL, {"group": -1, "index": -1, "state": True}, id="central"),
    ],
)
async def test_arm_sends_set_states(
    fake_cloud: FakeAmcCloud,
    amc_client: AmcCloudClient,
    target: object,
    fields: dict[str, object],
) -> None:
    await amc_client.connect()
    await amc_client.arm(target)  # type: ignore[arg-type]
    await fake_cloud.wait_for("setStates")
    sent = fake_cloud.sent("setStates")[0]
    assert sent == {
        "command": "setStates",
        "token": TOKEN,
        "centralID": CENTRAL_ID,
        "centralUsername": CENTRAL_USERNAME,
        "centralPassword": CENTRAL_PASSWORD,
        **fields,
    }


async def test_arm_changes_the_state_of_the_central(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    # The fake cloud, like the real one, only acts on boolean states.
    await amc_client.connect()
    await amc_client.arm(GROUP_1)
    await eventually(
        lambda: (
            amc_client.snapshot is not None
            and amc_client.snapshot.partition(GROUP_1).arm_state is ArmState.ARMED
        )  # type: ignore[union-attr]
    )
    await amc_client.disarm(GROUP_1)
    await eventually(
        lambda: (
            amc_client.snapshot is not None
            and amc_client.snapshot.partition(GROUP_1).arm_state is ArmState.DISARMED
        )  # type: ignore[union-attr]
    )


async def test_disarm_sends_false_state(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    await amc_client.disarm(GROUP_1)
    await fake_cloud.wait_for("setStates")
    assert fake_cloud.sent("setStates")[0]["state"] is False


async def test_commands_need_a_connection(amc_client: AmcCloudClient) -> None:
    with pytest.raises(AmcConnectionError):
        await amc_client.arm(GROUP_1)


async def test_run_reconnects_after_a_drop(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    async with running(amc_client):
        await fake_cloud.drop()
        await eventually(lambda: fake_cloud.logins == 2 and amc_client.available)


async def test_run_reports_unavailable_central_and_recovers(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    async with running(amc_client):
        fake_cloud.central_status = (-1, "not available")
        await fake_cloud.push({"command": "checkCentrals"})
        await eventually(lambda: not amc_client.available)
        fake_cloud.central_status = None
        await eventually(lambda: amc_client.available)


async def test_run_stops_when_the_account_is_rejected(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    await amc_client.connect()
    task = asyncio.create_task(amc_client.run())
    fake_cloud.login_status = "User not found"
    await fake_cloud.drop()
    with pytest.raises(AmcAuthError):
        async with asyncio.timeout(3):
            await task


async def test_run_tolerates_transient_central_login_errors(
    fake_cloud: FakeAmcCloud, websession: aiohttp.ClientSession
) -> None:
    central = CentralCredentials(CENTRAL_ID, CENTRAL_USERNAME, CENTRAL_PASSWORD)
    client = AmcCloudClient(websession, EMAIL, "secret", central, url=fake_cloud.url, timings=FAST)
    await client.connect()
    async with running(client):
        fake_cloud.central_status = (0, "wrong login X412/3.73")
        await fake_cloud.drop()
        await eventually(lambda: fake_cloud.logins >= 3)
        fake_cloud.central_status = None
        await eventually(lambda: client.available)


async def test_close_stops_run(fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient) -> None:
    await amc_client.connect()
    task = asyncio.create_task(amc_client.run())
    await asyncio.sleep(0.05)
    await amc_client.close()
    async with asyncio.timeout(2):
        await task
    assert not amc_client.available
