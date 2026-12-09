"""Fixtures for the Home Assistant side: the real client talks to the fake cloud."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import patch

import aiohttp
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.amc_cloud.client import (
    AmcCloudClient,
    CentralCredentials,
    validate_account,
)
from custom_components.amc_cloud.const import (
    CONF_CENTRAL_ID,
    CONF_CENTRAL_PASSWORD,
    CONF_CENTRAL_USERNAME,
    DOMAIN,
)

from ..conftest import FAST
from ..fake_cloud import (
    CENTRAL_ID,
    CENTRAL_PASSWORD,
    CENTRAL_USERNAME,
    EMAIL,
    PASSWORD,
    FakeAmcCloud,
)

ENTRY_DATA = {
    CONF_EMAIL: EMAIL,
    CONF_PASSWORD: PASSWORD,
    CONF_CENTRAL_ID: CENTRAL_ID,
    CONF_CENTRAL_USERNAME: CENTRAL_USERNAME,
    CONF_CENTRAL_PASSWORD: CENTRAL_PASSWORD,
}


@pytest.fixture
def cloud_client(fake_cloud: FakeAmcCloud, websession: aiohttp.ClientSession) -> Generator[None]:
    """Point every client the integration creates to the fake cloud."""

    def create_client(hass: HomeAssistant, data: dict[str, Any]) -> AmcCloudClient:
        return AmcCloudClient(
            websession,
            data[CONF_EMAIL],
            data[CONF_PASSWORD],
            CentralCredentials(
                data[CONF_CENTRAL_ID], data[CONF_CENTRAL_USERNAME], data[CONF_CENTRAL_PASSWORD]
            ),
            url=fake_cloud.url,
            timings=FAST,
        )

    async def validate(_: aiohttp.ClientSession, email: str, password: str) -> None:
        await validate_account(websession, email, password, url=fake_cloud.url, timings=FAST)

    with (
        patch("custom_components.amc_cloud.create_client", create_client),
        patch("custom_components.amc_cloud.config_flow.create_client", create_client),
        patch("custom_components.amc_cloud.config_flow.validate_account", validate),
    ):
        yield


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, title="Home", unique_id=CENTRAL_ID, data=dict(ENTRY_DATA))


@pytest.fixture
async def init_integration(
    cloud_client: None, hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> AsyncGenerator[MockConfigEntry]:
    """Set up the integration; requested after the cloud so it is torn down first."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    yield mock_config_entry
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
