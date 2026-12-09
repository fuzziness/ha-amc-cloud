"""Binary sensors: zone states, system faults, cloud connection."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import SystemItemKind, Zone
from .coordinator import AmcConfigEntry, AmcCoordinator
from .entity import AmcEntity, zone_device_info

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class AmcZoneDescription(BinarySensorEntityDescription):
    """A zone flag."""

    value_fn: Callable[[Zone], bool]


ZONE_DESCRIPTIONS: tuple[AmcZoneDescription, ...] = (
    AmcZoneDescription(
        key="open",
        name=None,
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda zone: zone.open,
    ),
    AmcZoneDescription(
        key="alarm",
        translation_key="zone_alarm",
        device_class=BinarySensorDeviceClass.SAFETY,
        value_fn=lambda zone: zone.alarm,
    ),
    AmcZoneDescription(
        key="fault",
        translation_key="zone_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        # How the central reports a zone fault is not confirmed yet.
        entity_registry_enabled_default=False,
        value_fn=lambda zone: zone.fault,
    ),
    AmcZoneDescription(
        key="bypassed",
        translation_key="zone_bypassed",
        value_fn=lambda zone: zone.bypassed,
    ),
)

SYSTEM_DESCRIPTIONS: dict[SystemItemKind, BinarySensorEntityDescription] = {
    SystemItemKind.POWER: BinarySensorEntityDescription(
        key="power",
        translation_key="power_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    SystemItemKind.PANEL_TAMPER: BinarySensorEntityDescription(
        key="panel_tamper",
        translation_key="panel_tamper",
        device_class=BinarySensorDeviceClass.TAMPER,
    ),
    SystemItemKind.LINE_TAMPER: BinarySensorEntityDescription(
        key="line_tamper",
        translation_key="line_tamper",
        device_class=BinarySensorDeviceClass.TAMPER,
    ),
    SystemItemKind.PHONE_LINE: BinarySensorEntityDescription(
        key="phone_line",
        translation_key="phone_line_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SystemItemKind.PERIPHERALS: BinarySensorEntityDescription(
        key="peripherals",
        translation_key="peripherals_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SystemItemKind.CONNECTIONS: BinarySensorEntityDescription(
        key="connections",
        translation_key="connections_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SystemItemKind.WIRELESS: BinarySensorEntityDescription(
        key="wireless",
        translation_key="wireless_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AmcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the binary sensors of a central."""
    coordinator = entry.runtime_data
    snapshot = coordinator.data
    entities: list[BinarySensorEntity] = [AmcCloudConnection(coordinator)]
    entities.extend(
        AmcZoneBinarySensor(coordinator, zone, description)
        for zone in snapshot.zones
        for description in ZONE_DESCRIPTIONS
    )
    entities.extend(
        AmcSystemBinarySensor(coordinator, item.index, SYSTEM_DESCRIPTIONS[item.kind])
        for item in snapshot.system
        if item.kind in SYSTEM_DESCRIPTIONS
    )
    async_add_entities(entities)


class AmcZoneBinarySensor(AmcEntity, BinarySensorEntity):
    """A flag of a zone, on the zone's own device."""

    entity_description: AmcZoneDescription

    def __init__(
        self, coordinator: AmcCoordinator, zone: Zone, description: AmcZoneDescription
    ) -> None:
        """Bind the sensor to a zone."""
        super().__init__(coordinator, f"zone_{zone.index}_{description.key}")
        self.entity_description = description
        self._index = zone.index
        self._attr_device_info = zone_device_info(coordinator, zone)

    @property
    @override
    def available(self) -> bool:
        """Return False if the zone disappeared from the central."""
        return super().available and self.coordinator.data.zone(self._index) is not None

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the flag."""
        zone = self.coordinator.data.zone(self._index)
        return self.entity_description.value_fn(zone) if zone else None


class AmcSystemBinarySensor(AmcEntity, BinarySensorEntity):
    """A fault reported in the system status of the central."""

    def __init__(
        self,
        coordinator: AmcCoordinator,
        index: int,
        description: BinarySensorEntityDescription,
    ) -> None:
        """Bind the sensor to a system status entry."""
        super().__init__(coordinator, f"system_{description.key}")
        self.entity_description = description
        self._index = index

    @property
    @override
    def is_on(self) -> bool | None:
        """Return True when the entry reports a fault."""
        item = self.coordinator.data.system_item(self._index)
        return item.fault if item else None


class AmcCloudConnection(AmcEntity, BinarySensorEntity):
    """Whether the central is reachable through the cloud; always available."""

    _attr_translation_key = "cloud_connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: AmcCoordinator) -> None:
        """Attach to the central."""
        super().__init__(coordinator, "cloud_connection")

    @property
    @override
    def available(self) -> bool:
        """Stay available so automations can react to a lost connection."""
        return True

    @property
    @override
    def is_on(self) -> bool:
        """Return True while connected."""
        return self.coordinator.client.available
