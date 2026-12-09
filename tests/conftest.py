"""Shared fixtures."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import aiohttp
import pytest

from custom_components.amc_cloud.client import AmcCloudClient, CentralCredentials, Timings

from .fake_cloud import (
    CENTRAL_ID,
    CENTRAL_PASSWORD,
    CENTRAL_USERNAME,
    EMAIL,
    PASSWORD,
    FakeAmcCloud,
)

# No heartbeat in tests: aiohttp can leave its timer behind after a close.
FAST = Timings(
    heartbeat=None,
    response_timeout=2,
    resync_interval=30,
    unavailable_retry=0.2,
    reconnect_min=0.01,
    reconnect_max=0.05,
    central_auth_retry=0.01,
    relogin_guard=0,
    central_auth_retries=3,
)


@pytest.fixture
async def fake_cloud(socket_enabled: None) -> AsyncGenerator[FakeAmcCloud]:
    """Run a fake cloud on localhost (sockets are blocked by default)."""
    cloud = FakeAmcCloud()
    await cloud.start()
    yield cloud
    await cloud.stop()


@pytest.fixture
async def websession() -> AsyncGenerator[aiohttp.ClientSession]:
    async with aiohttp.ClientSession() as session:
        yield session


@pytest.fixture
async def amc_client(
    fake_cloud: FakeAmcCloud, websession: aiohttp.ClientSession
) -> AsyncGenerator[AmcCloudClient]:
    client = AmcCloudClient(
        websession,
        EMAIL,
        PASSWORD,
        CentralCredentials(CENTRAL_ID, CENTRAL_USERNAME, CENTRAL_PASSWORD),
        url=fake_cloud.url,
        timings=FAST,
    )
    yield client
    await client.close()
