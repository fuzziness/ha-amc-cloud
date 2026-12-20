"""Export an allowlisted technical summary, never raw cloud data."""

from homeassistant.core import HomeAssistant

from .coordinator import AmcConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AmcConfigEntry
) -> dict[str, object]:
    """Return only model information, availability and entity counts."""
    snapshot = entry.runtime_data.data
    return {
        "available": entry.runtime_data.client.available,
        "connected": entry.runtime_data.client.connected,
        "model": snapshot.model,
        "firmware": snapshot.firmware,
        "protocol_version": snapshot.protocol_version,
        "partition_count": len(snapshot.partitions),
        "zone_count": len(snapshot.zones_by_index),
        "system_item_count": len(snapshot.system),
    }
