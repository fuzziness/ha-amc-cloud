"""The AMC Cloud integration: AMC Elettronica alarm centrals via the AMC cloud."""

import logging
import time

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.hass_dict import HassKey

from .client import (
    AmcAuthError,
    AmcCentralAuthError,
    AmcCloudClient,
    AmcError,
    AmcRateLimitedError,
    CentralCredentials,
    Timings,
    UnsupportedProtocolError,
)
from .const import (
    CONF_CENTRAL_ID,
    CONF_CENTRAL_PASSWORD,
    CONF_CENTRAL_USERNAME,
    CONF_DISCONNECT_GRACE,
    DOMAIN,
)
from .coordinator import AmcConfigEntry, AmcCoordinator
from .entity import central_device_info

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
]

# Monotonic deadline per account before trying to log in again after the cloud
# rate limited us. Kept outside the entry so reloads and retries respect it.
LOGIN_COOLDOWN: HassKey[dict[str, float]] = HassKey(f"{DOMAIN}_login_cooldown")


def create_client(
    hass: HomeAssistant, data: dict[str, str], *, disconnect_grace: float | None = None
) -> AmcCloudClient:
    """Build a client from config entry data."""
    timings = Timings(disconnect_grace=disconnect_grace) if disconnect_grace is not None else None
    return AmcCloudClient(
        async_get_clientsession(hass),
        data[CONF_EMAIL],
        data[CONF_PASSWORD],
        CentralCredentials(
            central_id=data[CONF_CENTRAL_ID],
            username=data[CONF_CENTRAL_USERNAME],
            password=data[CONF_CENTRAL_PASSWORD],
        ),
        timings=timings,
    )


async def async_setup_entry(hass: HomeAssistant, entry: AmcConfigEntry) -> None:
    """Connect to the central and set up its entities."""
    cooldowns = hass.data.setdefault(LOGIN_COOLDOWN, {})
    account = entry.data[CONF_EMAIL].lower()
    if (remaining := cooldowns.get(account, 0) - time.monotonic()) > 0:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="rate_limited",
            retry_after=remaining,
        )

    client = create_client(
        hass, dict(entry.data), disconnect_grace=entry.options.get(CONF_DISCONNECT_GRACE)
    )
    try:
        await client.connect()
    except (AmcAuthError, AmcCentralAuthError) as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="invalid_auth"
        ) from err
    except UnsupportedProtocolError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unsupported_protocol",
            translation_placeholders={"version": str(err.version)},
        ) from err
    except AmcRateLimitedError as err:
        cooldowns[account] = time.monotonic() + err.retry_after
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="rate_limited",
            retry_after=err.retry_after,
        ) from err
    except AmcError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err

    entry.async_on_unload(client.close)
    assert client.snapshot is not None
    # Register the central first: zones are child devices and need its id.
    central = dr.async_get(hass).async_get_or_create_from_info(
        config_entry_id=entry.entry_id, device_info=central_device_info(client.snapshot)
    )
    coordinator = AmcCoordinator(hass, entry, client, central.id)
    entry.async_on_unload(client.add_listener(coordinator.async_client_changed))
    entry.runtime_data = coordinator
    entry.async_create_background_task(
        hass, _async_keep_connected(hass, entry, client), f"{DOMAIN} {entry.entry_id}"
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def _async_keep_connected(
    hass: HomeAssistant, entry: AmcConfigEntry, client: AmcCloudClient
) -> None:
    """Run the client until unload; ask the user only when they must act."""
    try:
        await client.run()
    except AmcAuthError, AmcCentralAuthError:
        _LOGGER.warning("The AMC cloud rejected the credentials")
        entry.async_start_reauth(hass)
    except UnsupportedProtocolError as err:
        _LOGGER.error("%s", err)


async def async_unload_entry(hass: HomeAssistant, entry: AmcConfigEntry) -> None:
    """Unload the entities; the client is closed by the unload callbacks."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
