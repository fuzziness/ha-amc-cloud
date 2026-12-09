"""Base entity: one device per central, zones as child devices."""

from typing import override

from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import CentralSnapshot, Zone
from .const import DOMAIN, MANUFACTURER
from .coordinator import AmcCoordinator


def central_device_info(snapshot: CentralSnapshot) -> DeviceInfo:
    """Describe the central as a device."""
    return DeviceInfo(
        identifiers={(DOMAIN, snapshot.central_id)},
        name=snapshot.name,
        manufacturer=MANUFACTURER,
        model=snapshot.model,
        sw_version=snapshot.firmware,
    )


def zone_device_info(coordinator: AmcCoordinator, zone: Zone) -> ChildDeviceInfo:
    """Describe a zone as a logical part (child device) of the central."""
    return ChildDeviceInfo(
        identifiers={(DOMAIN, f"{coordinator.data.central_id}_zone_{zone.index}")},
        parent_device_id=coordinator.central_device_id,
        name=zone.name,
    )


class AmcEntity(CoordinatorEntity[AmcCoordinator]):
    """An entity of an AMC central."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AmcCoordinator, key: str) -> None:
        """Attach the entity to the central device."""
        super().__init__(coordinator)
        snapshot = coordinator.data
        self._attr_unique_id = f"{snapshot.central_id}_{key}"
        self._attr_device_info = central_device_info(snapshot)

    @property
    @override
    def available(self) -> bool:
        """Return True while the cloud and the central are reachable."""
        return super().available and self.coordinator.client.available
