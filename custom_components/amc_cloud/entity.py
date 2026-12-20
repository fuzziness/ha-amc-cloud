"""Base entity: one device per central, zones as child devices."""

from typing import override

from homeassistant.helpers.device_registry import ChildDeviceInfo
from homeassistant.helpers.entity import Entity

from . import AmcRuntimeData, central_device_info
from .client import Zone
from .const import DOMAIN


def zone_device_info(runtime: AmcRuntimeData, zone: Zone) -> ChildDeviceInfo:
    """Describe a zone as a logical part (child device) of the central."""
    return ChildDeviceInfo(
        identifiers={(DOMAIN, f"{runtime.snapshot.central_id}_zone_{zone.index}")},
        parent_device_id=runtime.central_device_id,
        name=zone.name,
    )


class AmcEntity(Entity):
    """An entity of an AMC central."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: AmcRuntimeData, key: str) -> None:
        """Attach the entity to the central device."""
        self._runtime = runtime
        snapshot = runtime.snapshot
        self._attr_unique_id = f"{snapshot.central_id}_{key}"
        self._attr_device_info = central_device_info(snapshot)

    @override
    async def async_added_to_hass(self) -> None:
        """Subscribe to the client for the lifetime of the entity."""
        await super().async_added_to_hass()
        self.async_on_remove(self._runtime.client.add_listener(self.async_write_ha_state))

    @property
    @override
    def available(self) -> bool:
        """Include the grace period for the last confirmed state."""
        return self._runtime.client.available
