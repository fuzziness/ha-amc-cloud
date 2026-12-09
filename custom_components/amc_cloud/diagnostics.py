"""Diagnostics: entry settings and the raw central document, redacted."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_CODE, CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_CENTRAL_ID, CONF_CENTRAL_PASSWORD, CONF_CENTRAL_USERNAME
from .coordinator import AmcConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_CODE,
    CONF_CENTRAL_ID,
    CONF_CENTRAL_USERNAME,
    CONF_CENTRAL_PASSWORD,
    "central_id",
    "title",
    "unique_id",
    "realName",
    "name",
    "surname",
    "users",
    "pin",
    "userPIN",
    "token",
    "videos",
}


def _plain(value: Any) -> Any:
    """Turn tuples and sets into lists, which async_redact_data walks into."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_plain(item) for item in value)
    return value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AmcConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without credentials, ids or names."""
    coordinator = entry.runtime_data
    client = coordinator.client
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "available": client.available,
        "capabilities": asdict(client.capabilities) if client.capabilities else None,
        "snapshot": async_redact_data(_plain(coordinator.data.as_dict()), TO_REDACT),
        "raw_central": async_redact_data(client.raw_central, TO_REDACT),
    }
