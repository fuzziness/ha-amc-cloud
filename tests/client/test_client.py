"""AmcCloudClient against a fake cloud."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import contextlib
from copy import deepcopy
from dataclasses import replace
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
    Target,
    Timings,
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
    eventually,
)

GROUP_1 = PartitionRef(PartitionKind.GROUP, 1)
ROOT = f"/centrals/{CENTRAL_ID}"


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
    assert err.value.retry_after == 600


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


@pytest.mark.parametrize("path", ["data/2/list/99", "data/2/list/-1/name"])
async def test_bad_patch_triggers_a_reload(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, path: str
) -> None:
    await amc_client.connect()
    await fake_cloud.push_patch({"op": "replace", "path": f"{ROOT}/{path}", "value": {}})
    await fake_cloud.wait_for("getStates", count=2)


@pytest.mark.parametrize("failure", ["missing_sections", "invalid_partition", "partial_patch"])
async def test_unconfirmed_state_blocks_commands_until_full_refresh(
    amc_client: AmcCloudClient,
    fake_cloud: FakeAmcCloud,
    failure: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    before = await amc_client.connect()
    session = amc_client._session
    assert session is not None
    message: dict[str, object]
    if failure == "partial_patch":
        message = {
            "command": "applyPatch",
            "patch": [
                {"op": "replace", "path": f"{ROOT}/realName", "value": "Partial"},
                {"op": "remove", "path": f"{ROOT}/missing"},
            ],
        }
    else:
        raw = deepcopy(fake_cloud.central)
        if failure == "missing_sections":
            del raw["data"]
        else:
            del raw["data"][0]["list"][0]["states"]["bit_on"]
        message = {"command": "getStates", "centrals": {CENTRAL_ID: raw}}
    session._handle_text(json.dumps(message))
    assert amc_client.snapshot is before
    assert not amc_client.available
    assert "no confirmed central state" in caplog.text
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
    following: dict[str, object]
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
    target: Target,
    fields: dict[str, object],
) -> None:
    await amc_client.connect()
    await amc_client.arm(target)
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

    def state() -> ArmState:
        snapshot = amc_client.snapshot
        assert snapshot is not None
        partition = snapshot.partition(GROUP_1)
        assert partition is not None
        return partition.arm_state

    await amc_client.arm(GROUP_1)
    await eventually(lambda: state() is ArmState.ARMED)
    await amc_client.disarm(GROUP_1)
    await eventually(lambda: state() is ArmState.DISARMED)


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
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.amc_cloud.client")
    before = await amc_client.connect()
    changes: list[tuple[bool, bool]] = []
    amc_client.add_listener(lambda: changes.append((amc_client.connected, amc_client.available)))
    fake_cloud.hold_states = True
    async with running(amc_client):
        await fake_cloud.drop()
        await fake_cloud.wait_for("getStates", count=2)
        assert changes == [(False, True)]
        assert amc_client.snapshot is before
        timer = amc_client._grace_timer
        assert timer is not None
        # A new session has logged in but has no confirmed state yet.
        with pytest.raises(AmcConnectionError):
            await amc_client.arm(GROUP_1)
        assert not fake_cloud.sent("setStates")
        await fake_cloud.push_states()
        await eventually(lambda: amc_client.connected)
        assert changes == [(False, True), (True, True)]
        assert timer.cancelled()

        await fake_cloud.drop()
        await fake_cloud.wait_for("getStates", count=3)
        next_timer = amc_client._grace_timer
        assert next_timer is not None
        assert next_timer.when() > timer.when()
        fake_cloud.central["realName"] = "Updated"
        await fake_cloud.push_states()
        await eventually(lambda: amc_client.connected)
        assert amc_client.snapshot is not None
        assert amc_client.snapshot.name == "Updated"
        assert changes == [(False, True), (True, True)] * 2
        assert "Connection closed: connection closed by the AMC cloud" in caplog.text
        assert not [record for record in caplog.records if record.levelno >= logging.WARNING]


async def test_failed_resync_keeps_original_deadline_and_backoff(
    fake_cloud: FakeAmcCloud,
    amc_client: AmcCloudClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    amc_client._timings = replace(FAST, disconnect_grace=0.5, reconnect_min=5, reconnect_max=10)
    before = await amc_client.connect()
    fake_cloud.hold_states = True
    delays: list[float] = []
    retry = asyncio.Event()

    async def sleep(delay: float) -> None:
        delays.append(delay)
        if len(delays) == 3:
            await retry.wait()

    monkeypatch.setattr(amc_client, "_sleep", sleep)
    monkeypatch.setattr("random.uniform", lambda low, high: 1.0)
    async with running(amc_client):
        try:
            await fake_cloud.drop()
            await fake_cloud.wait_for("getStates", count=2)
            deadline = amc_client._grace_timer
            assert deadline is not None
            for count in (3, 4):
                await fake_cloud.drop()
                await fake_cloud.wait_for("getStates", count=count)
                assert amc_client._grace_timer is deadline
                assert amc_client.snapshot is before
            await fake_cloud.drop()
            await eventually(lambda: not amc_client.available)
            assert delays == [5, 10, 10]
            assert not amc_client.connected
            assert amc_client.snapshot is before
            assert caplog.messages.count("Central is unavailable: connection lost") == 1
            fake_cloud.central["realName"] = "Resynced"
            fake_cloud.hold_states = False
        finally:
            retry.set()
        await eventually(lambda: amc_client.connected)
        assert amc_client.available
        assert amc_client.snapshot is not None
        assert amc_client.snapshot.name == "Resynced"


async def test_invalid_resync_ends_grace_immediately(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, caplog: pytest.LogCaptureFixture
) -> None:
    before = await amc_client.connect()
    fake_cloud.hold_states = True
    async with running(amc_client):
        await fake_cloud.drop()
        await fake_cloud.wait_for("getStates", count=2)
        await fake_cloud.push(
            {"command": "getStates", "layout": "list", "centrals": {CENTRAL_ID: {"statusID": 1}}}
        )
        await eventually(lambda: not amc_client.available)
        assert "no confirmed central state" in caplog.text
        assert amc_client.snapshot is before
        await fake_cloud.wait_for("getStates", count=3)
        assert not amc_client.connected
        await fake_cloud.push_states()
        await eventually(lambda: amc_client.connected)


async def test_close_cancels_grace(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, caplog: pytest.LogCaptureFixture
) -> None:
    await amc_client.connect()
    fake_cloud.hold_states = True
    async with running(amc_client):
        await fake_cloud.drop()
        await fake_cloud.wait_for("getStates", count=2)
        timer = amc_client._grace_timer
        assert timer is not None
    assert timer.cancelled()
    assert not amc_client.available
    assert "Central is unavailable" not in caplog.text


async def test_close_during_reconnect_login(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await amc_client.connect()
    login = fake_cloud._login

    async def close_before_reply(ws: web.WebSocketResponse, data: dict[str, object]) -> bool:
        await amc_client.close()
        return await login(ws, data)

    monkeypatch.setattr(fake_cloud, "_login", close_before_reply)
    async with running(amc_client) as task:
        await fake_cloud.drop()
        async with asyncio.timeout(3):
            await task
        assert not amc_client.available
        assert len(fake_cloud.sent("getStates")) == 1


@pytest.mark.parametrize("during_refresh", [False, True])
async def test_run_respects_rate_limit(
    fake_cloud: FakeAmcCloud,
    amc_client: AmcCloudClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    during_refresh: bool,
) -> None:
    await amc_client.connect()
    delays: list[float] = []
    original_sleep = amc_client._sleep

    async def sleep(delay: float) -> None:
        delays.append(delay)
        await original_sleep(delay)

    monkeypatch.setattr(amc_client, "_sleep", sleep)
    async with running(amc_client):
        fake_cloud.login_status = "too many requests"
        if during_refresh:
            fake_cloud.please_login_once = True
            await fake_cloud.push({"command": "checkCentrals"})
        else:
            await fake_cloud.drop()
        await eventually(lambda: bool(delays))
        assert fake_cloud.logins == 2
        assert delays == [pytest.approx(600, abs=1)]
        assert not amc_client.connected
        assert not amc_client.available
        assert "rate limiting logins" in caplog.text


async def test_default_backoff(amc_client: AmcCloudClient, monkeypatch: pytest.MonkeyPatch) -> None:
    amc_client._timings = replace(Timings(), heartbeat=None)
    monkeypatch.setattr("random.uniform", lambda low, high: 1.0)
    await amc_client.connect()
    assert [amc_client._backoff() for _ in range(8)] == [5, 10, 20, 40, 80, 160, 300, 300]
    assert amc_client._timings.central_auth_retry == 60
    await amc_client._drop_session()
    await amc_client.connect()
    assert amc_client._backoff() == 5


async def test_periodic_refresh_updates_state_without_a_push(
    fake_cloud: FakeAmcCloud, amc_client: AmcCloudClient
) -> None:
    amc_client._timings = replace(FAST, resync_interval=0.05)
    await amc_client.connect()
    fake_cloud.central["realName"] = "Updated"
    async with running(amc_client):
        await eventually(
            lambda: amc_client.snapshot is not None and amc_client.snapshot.name == "Updated"
        )
        assert amc_client.connected
        assert fake_cloud.logins == 1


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
        assert not client.available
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
