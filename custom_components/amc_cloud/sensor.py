"""Sensors: GSM signal and battery level of the central."""

from typing import override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import SystemItemKind
from .coordinator import AmcConfigEntry, AmcCoordinator
from .entity import AmcEntity

PARALLEL_UPDATES = 0

DESCRIPTIONS: dict[SystemItemKind, SensorEntityDescription] = {
    SystemItemKind.GSM_SIGNAL: SensorEntityDescription(
        key="gsm_signal",
        translation_key="gsm_signal",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SystemItemKind.BATTERY: SensorEntityDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AmcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the level sensors of a central."""
    coordinator = entry.runtime_data
    async_add_entities(
        AmcLevelSensor(coordinator, item.index, DESCRIPTIONS[item.kind])
        for item in coordinator.data.system
        if item.kind in DESCRIPTIONS
    )


class AmcLevelSensor(AmcEntity, SensorEntity):
    """A level (0-100 %) from the system status of the central."""

    def __init__(
        self, coordinator: AmcCoordinator, index: int, description: SensorEntityDescription
    ) -> None:
        """Bind the sensor to a system status entry."""
        super().__init__(coordinator, f"system_{description.key}")
        self.entity_description = description
        self._index = index

    @property
    @override
    def native_value(self) -> int | None:
        """Return the level."""
        item = self.coordinator.data.system_item(self._index)
        return item.level if item else None
