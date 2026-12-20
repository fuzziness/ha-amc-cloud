"""Config flow, reauth, reconfigure and options."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_CODE, CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.amc_cloud.const import (
    CONF_AWAY_PARTITIONS,
    CONF_CENTRAL_ID,
    CONF_CENTRAL_PASSWORD,
    CONF_CENTRAL_USERNAME,
    CONF_CODE_ARM_REQUIRED,
    CONF_DISCONNECT_GRACE,
    CONF_NIGHT_PARTITIONS,
    DOMAIN,
)

from ..fake_cloud import (
    CENTRAL_ID,
    CENTRAL_PASSWORD,
    CENTRAL_USERNAME,
    EMAIL,
    PASSWORD,
    FakeAmcCloud,
)
from .conftest import ENTRY_DATA

ACCOUNT = {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
CENTRAL = {
    CONF_CENTRAL_ID: CENTRAL_ID.lower(),
    CONF_CENTRAL_USERNAME: CENTRAL_USERNAME,
    CONF_CENTRAL_PASSWORD: CENTRAL_PASSWORD,
}


async def start_central_step(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ACCOUNT)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "central"
    return result["flow_id"]


@pytest.mark.usefixtures("cloud_client")
async def test_full_flow(hass: HomeAssistant) -> None:
    flow_id = await start_central_step(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CENTRAL)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == CENTRAL_ID
    await hass.async_block_till_done()


@pytest.mark.usefixtures("cloud_client")
async def test_wrong_account_then_right(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ACCOUNT)
    assert result["step_id"] == "central"


@pytest.mark.usefixtures("cloud_client")
async def test_rate_limited_account(hass: HomeAssistant, fake_cloud: FakeAmcCloud) -> None:
    fake_cloud.login_status = "too many requests"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ACCOUNT)
    assert result["errors"] == {"base": "rate_limited"}


@pytest.mark.usefixtures("cloud_client")
@pytest.mark.parametrize(
    ("central", "error"),
    [
        pytest.param({CONF_CENTRAL_ID: "nope"}, {CONF_CENTRAL_ID: "invalid_central_id"}, id="id"),
        pytest.param(
            {CONF_CENTRAL_PASSWORD: "wrong"}, {"base": "invalid_central_auth"}, id="password"
        ),
        pytest.param(
            {CONF_CENTRAL_ID: "F" * 32}, {"base": "central_unavailable"}, id="unknown-central"
        ),
    ],
)
async def test_central_errors(
    hass: HomeAssistant, central: dict[str, str], error: dict[str, str]
) -> None:
    flow_id = await start_central_step(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, {**CENTRAL, **central})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == error
    result = await hass.config_entries.flow.async_configure(flow_id, CENTRAL)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


@pytest.mark.usefixtures("cloud_client")
async def test_unsupported_protocol_aborts(hass: HomeAssistant, fake_cloud: FakeAmcCloud) -> None:
    fake_cloud.central["amcProtoVer"] = 3
    flow_id = await start_central_step(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CENTRAL)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "unsupported_protocol"
    assert result["description_placeholders"] is not None
    assert result["description_placeholders"]["version"] == "3"


@pytest.mark.usefixtures("cloud_client")
async def test_already_configured(hass: HomeAssistant, mock_config_entry: MockConfigEntry) -> None:
    mock_config_entry.add_to_hass(hass)
    flow_id = await start_central_step(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CENTRAL)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(
        init_integration, data={**init_integration.data, CONF_PASSWORD: "old"}
    )
    result = await init_integration.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong", CONF_CENTRAL_PASSWORD: CENTRAL_PASSWORD}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: PASSWORD, CONF_CENTRAL_PASSWORD: CENTRAL_PASSWORD}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert init_integration.data[CONF_PASSWORD] == PASSWORD
    await hass.async_block_till_done()


async def test_reconfigure(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    result = await init_integration.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_EMAIL: EMAIL,
            CONF_PASSWORD: PASSWORD,
            CONF_CENTRAL_USERNAME: CENTRAL_USERNAME,
            CONF_CENTRAL_PASSWORD: CENTRAL_PASSWORD,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()


async def test_options(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    old_client = init_integration.runtime_data.client
    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    assert result["step_id"] == "init"
    assert result["data_schema"] is not None
    assert result["data_schema"]({})[CONF_DISCONNECT_GRACE] == 12
    options = {
        CONF_CODE: "1234",
        CONF_CODE_ARM_REQUIRED: False,
        CONF_AWAY_PARTITIONS: ["group_0"],
        CONF_NIGHT_PARTITIONS: ["group_1"],
        CONF_DISCONNECT_GRACE: 5,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert init_integration.runtime_data.client is not old_client
    assert not old_client._listeners
    assert init_integration.options[CONF_CODE] == "1234"
    assert init_integration.options[CONF_DISCONNECT_GRACE] == 5
    state = hass.states.get("alarm_control_panel.home")
    assert state is not None
    assert state.attributes["code_format"] == "number"
    assert state.attributes["code_arm_required"] is False
