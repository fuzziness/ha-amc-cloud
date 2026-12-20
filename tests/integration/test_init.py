"""Setup, entities, commands, push updates, availability, diagnostics."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import PropertyMock, patch

from homeassistant.components.alarm_control_panel import (
    DOMAIN as ALARM_DOMAIN,
    SERVICE_ALARM_ARM_AWAY,
    SERVICE_ALARM_DISARM,
    AlarmControlPanelEntityFeature as PanelFeature,
    AlarmControlPanelState,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CODE, ATTR_ENTITY_ID, CONF_CODE, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.amc_cloud.client import AmcCloudClient, Capabilities, UserAuth
from custom_components.amc_cloud.const import (
    CONF_AWAY_PARTITIONS,
    CONF_CODE_ARM_REQUIRED,
    CONF_DISCONNECT_GRACE,
    CONF_HOME_PARTITIONS,
    CONF_NIGHT_PARTITIONS,
)
from custom_components.amc_cloud.diagnostics import async_get_config_entry_diagnostics

from ..fake_cloud import CENTRAL_ID, FakeAmcCloud, eventually

CENTRAL_PANEL = "alarm_control_panel.home"
GROUP_1_PANEL = "alarm_control_panel.home_group_group_1"
ROOT = f"/centrals/{CENTRAL_ID}"


def state_of(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def test_entities(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    assert init_integration.state is ConfigEntryState.LOADED
    assert state_of(hass, CENTRAL_PANEL) == AlarmControlPanelState.ARMED_AWAY
    assert state_of(hass, GROUP_1_PANEL) == AlarmControlPanelState.DISARMED
    assert state_of(hass, "alarm_control_panel.home_area_area_0") == "armed_away"
    assert state_of(hass, "binary_sensor.home_zone_12") == "on"  # zone 12 is open in the fixture
    assert state_of(hass, "binary_sensor.home_zone_0") == "off"
    assert state_of(hass, "binary_sensor.home_zone_0_bypassed") == "off"
    assert state_of(hass, "sensor.home_battery") == "100"
    assert state_of(hass, "binary_sensor.home_mains_power") == "off"
    assert state_of(hass, "binary_sensor.home_cloud_connection") == "on"


async def test_devices(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    registry = dr.async_get(hass)
    entry_id = init_integration.entry_id
    central = registry.async_get_device_by_identifier(("amc_cloud", CENTRAL_ID), entry_id)
    assert central is not None
    assert (central.manufacturer, central.model, central.sw_version) == (
        "AMC Elettronica",
        "X412",
        "3.73",
    )
    zone = registry.async_get_child_device_by_identifier(
        ("amc_cloud", f"{CENTRAL_ID}_zone_12"), entry_id
    )
    assert zone is not None
    assert zone.parent_device_id == central.id
    assert zone.name == "Zone 12"


async def test_arm_partition(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    await hass.services.async_call(
        ALARM_DOMAIN, SERVICE_ALARM_ARM_AWAY, {ATTR_ENTITY_ID: GROUP_1_PANEL}, blocking=True
    )
    await fake_cloud.wait_for("setStates")
    sent = fake_cloud.sent("setStates")[0]
    assert (sent["group"], sent["index"], sent["state"]) == (0, 1, True)


async def test_disarm_central_disarms_armed_partitions(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    await hass.services.async_call(
        ALARM_DOMAIN, SERVICE_ALARM_DISARM, {ATTR_ENTITY_ID: CENTRAL_PANEL}, blocking=True
    )
    await fake_cloud.wait_for("setStates", count=4)
    targets = {(m["group"], m["index"]) for m in fake_cloud.sent("setStates")}
    assert targets == {(0, 0), (1, 0), (1, 1), (1, 2)}
    assert all(m["state"] is False for m in fake_cloud.sent("setStates"))


async def test_code_is_checked(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    hass.config_entries.async_update_entry(init_integration, options={CONF_CODE: "1234"})
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            ALARM_DOMAIN,
            SERVICE_ALARM_DISARM,
            {ATTR_ENTITY_ID: GROUP_1_PANEL, ATTR_CODE: "0000"},
            blocking=True,
        )
    assert not fake_cloud.sent("setStates")
    await hass.services.async_call(
        ALARM_DOMAIN,
        SERVICE_ALARM_DISARM,
        {ATTR_ENTITY_ID: GROUP_1_PANEL, ATTR_CODE: "1234"},
        blocking=True,
    )
    await fake_cloud.wait_for("setStates")


@pytest.fixture
def central_checks_pin() -> Generator[None]:
    """Make the panels believe the central checks a user PIN."""
    with patch.object(
        AmcCloudClient,
        "capabilities",
        new_callable=PropertyMock,
        return_value=Capabilities(requires_user_pin=True, whole_central_command=True),
    ):
        yield


async def _set_options(
    hass: HomeAssistant, entry: MockConfigEntry, options: dict[str, Any]
) -> None:
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def test_overlapping_modes_keep_priority(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    await _set_options(
        hass,
        init_integration,
        {
            CONF_AWAY_PARTITIONS: [],
            CONF_NIGHT_PARTITIONS: ["group_0"],
            CONF_HOME_PARTITIONS: ["area_0"],
        },
    )
    panel = hass.states.get(CENTRAL_PANEL)
    assert panel is not None
    assert panel.attributes["supported_features"] == PanelFeature.ARM_NIGHT | PanelFeature.ARM_HOME
    # Both modes match the fixture. Night has priority until group 0 changes.
    assert panel.state == AlarmControlPanelState.ARMED_NIGHT
    fake_cloud.central["data"][0]["list"][0]["states"]["bit_on"] = 0
    await fake_cloud.push_states()
    await eventually(lambda: state_of(hass, CENTRAL_PANEL) == AlarmControlPanelState.ARMED_HOME)


async def test_stored_pin_is_still_asked_to_disarm(
    hass: HomeAssistant, central_checks_pin: None, init_integration: MockConfigEntry
) -> None:
    await _set_options(hass, init_integration, {CONF_CODE: "1234", CONF_CODE_ARM_REQUIRED: False})
    state = hass.states.get(GROUP_1_PANEL)
    assert state is not None
    assert state.attributes["code_format"] == "number"
    assert state.attributes["code_arm_required"] is False
    with (
        patch.object(AmcCloudClient, "arm", autospec=True) as arm,
        patch.object(AmcCloudClient, "disarm", autospec=True) as disarm,
    ):
        for data in (
            {ATTR_ENTITY_ID: GROUP_1_PANEL},
            {ATTR_ENTITY_ID: GROUP_1_PANEL, ATTR_CODE: "0000"},
        ):
            with pytest.raises(ServiceValidationError):
                await hass.services.async_call(
                    ALARM_DOMAIN, SERVICE_ALARM_DISARM, data, blocking=True
                )
        disarm.assert_not_called()
        await hass.services.async_call(
            ALARM_DOMAIN,
            SERVICE_ALARM_DISARM,
            {ATTR_ENTITY_ID: GROUP_1_PANEL, ATTR_CODE: "1234"},
            blocking=True,
        )
        assert disarm.call_args.args[2] == UserAuth("1234")
        await hass.services.async_call(
            ALARM_DOMAIN, SERVICE_ALARM_ARM_AWAY, {ATTR_ENTITY_ID: GROUP_1_PANEL}, blocking=True
        )
        assert arm.call_args.args[2] == UserAuth("1234")


async def test_central_pin_is_asked_when_not_stored(
    hass: HomeAssistant, central_checks_pin: None, init_integration: MockConfigEntry
) -> None:
    state = hass.states.get(GROUP_1_PANEL)
    assert state is not None
    assert state.attributes["code_format"] == "number"
    assert state.attributes["code_arm_required"] is True
    with patch.object(AmcCloudClient, "disarm", autospec=True) as disarm:
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                ALARM_DOMAIN, SERVICE_ALARM_DISARM, {ATTR_ENTITY_ID: GROUP_1_PANEL}, blocking=True
            )
        disarm.assert_not_called()
        await hass.services.async_call(
            ALARM_DOMAIN,
            SERVICE_ALARM_DISARM,
            {ATTR_ENTITY_ID: GROUP_1_PANEL, ATTR_CODE: "5678"},
            blocking=True,
        )
        assert disarm.call_args.args[2] == UserAuth("5678")


async def test_push_updates_entities(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    states = {"bit_showHide": 1, "bit_on": 1, "bit_exludable": 1, "bit_opened": 1}
    await fake_cloud.push_patch(
        {"op": "replace", "path": f"{ROOT}/data/2/list/0/states", "value": states}
    )
    await eventually(lambda: state_of(hass, "binary_sensor.home_zone_0") == "on")


@pytest.mark.parametrize("grace", [None, 0, 1])
async def test_cloud_drop_and_resync(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    fake_cloud: FakeAmcCloud,
    grace: int | None,
) -> None:
    if grace is not None:
        await _set_options(hass, init_integration, {CONF_DISCONNECT_GRACE: grace})
    cloud = "binary_sensor.home_cloud_connection"
    zone = "binary_sensor.home_zone_0"
    requests = len(fake_cloud.sent("getStates"))
    fake_cloud.hold_states = True
    await fake_cloud.drop()
    await fake_cloud.wait_for("getStates", count=requests + 1)
    assert state_of(hass, cloud) == "off"
    if grace != 0:
        assert state_of(hass, CENTRAL_PANEL) == AlarmControlPanelState.ARMED_AWAY
        assert state_of(hass, zone) == "off"
        assert state_of(hass, "sensor.home_battery") == "100"
    if grace is not None:
        await eventually(lambda: state_of(hass, CENTRAL_PANEL) == STATE_UNAVAILABLE)
        assert state_of(hass, zone) == STATE_UNAVAILABLE
        assert state_of(hass, "sensor.home_battery") == STATE_UNAVAILABLE
        assert state_of(hass, cloud) == "off"
    fake_cloud.central["data"][2]["list"][0]["states"]["bit_opened"] = 1
    await fake_cloud.push_states()
    await eventually(lambda: state_of(hass, cloud) == "on")
    assert state_of(hass, CENTRAL_PANEL) == AlarmControlPanelState.ARMED_AWAY
    assert state_of(hass, zone) == "on"
    assert state_of(hass, "sensor.home_battery") == "100"


async def test_unavailable_central(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    fake_cloud.central_status = (-1, "not available")
    await fake_cloud.push({"command": "checkCentrals"})
    await eventually(lambda: state_of(hass, CENTRAL_PANEL) == STATE_UNAVAILABLE)
    assert state_of(hass, "binary_sensor.home_cloud_connection") == "off"
    fake_cloud.central_status = None
    await eventually(lambda: state_of(hass, CENTRAL_PANEL) != STATE_UNAVAILABLE)


@pytest.mark.usefixtures("cloud_client")
async def test_setup_retry_when_central_offline(
    hass: HomeAssistant, fake_cloud: FakeAmcCloud, mock_config_entry: MockConfigEntry
) -> None:
    fake_cloud.central_status = (-1, "not available")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.usefixtures("cloud_client")
async def test_reload_respects_login_cooldown(
    hass: HomeAssistant, fake_cloud: FakeAmcCloud, mock_config_entry: MockConfigEntry
) -> None:
    fake_cloud.login_status = "too many requests"
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert fake_cloud.logins == 1

    fake_cloud.login_status = "Logged"
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert fake_cloud.logins == 1


@pytest.mark.usefixtures("cloud_client")
async def test_setup_starts_reauth_on_bad_credentials(
    hass: HomeAssistant, fake_cloud: FakeAmcCloud, mock_config_entry: MockConfigEntry
) -> None:
    fake_cloud.login_status = "User not found"
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_lost_credentials_start_reauth(
    hass: HomeAssistant, init_integration: MockConfigEntry, fake_cloud: FakeAmcCloud
) -> None:
    fake_cloud.login_status = "User not found"
    await fake_cloud.drop()
    await eventually(lambda: bool(hass.config_entries.flow.async_progress()))
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["source"] == "reauth"
    assert state_of(hass, CENTRAL_PANEL) == STATE_UNAVAILABLE


async def test_diagnostics_hide_secrets(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    diagnostics = await async_get_config_entry_diagnostics(hass, init_integration)
    snapshot = init_integration.runtime_data.snapshot
    assert diagnostics == {
        "available": True,
        "connected": True,
        "model": "X412",
        "firmware": "3.73",
        "protocol_version": 1,
        "partition_count": len(snapshot.partitions),
        "zone_count": len(snapshot.zones),
        "system_item_count": len(snapshot.system),
    }
