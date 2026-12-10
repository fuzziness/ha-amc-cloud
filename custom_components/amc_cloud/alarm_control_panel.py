"""Alarm panels: one per group and area, plus one for the whole central."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import override

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.const import CONF_CODE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import (
    AmcCommandError,
    AmcConnectionError,
    ArmState,
    PartitionKind,
    PartitionRef,
    UserAuth,
)
from .const import (
    CONF_AWAY_PARTITIONS,
    CONF_CODE_ARM_REQUIRED,
    CONF_HOME_PARTITIONS,
    CONF_NIGHT_PARTITIONS,
    CONF_USER_INDEX,
    DOMAIN,
)
from .coordinator import AmcConfigEntry, AmcCoordinator
from .entity import AmcEntity

PARALLEL_UPDATES = 1

_STATES = {
    ArmState.DISARMED: AlarmControlPanelState.DISARMED,
    ArmState.ARMING: AlarmControlPanelState.ARMING,
    ArmState.ARMED: AlarmControlPanelState.ARMED_AWAY,
    ArmState.TRIGGERED: AlarmControlPanelState.TRIGGERED,
}
_ARMED = {ArmState.ARMING, ArmState.ARMED, ArmState.TRIGGERED}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AmcConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the panels of a central."""
    coordinator = entry.runtime_data
    entities: list[AlarmControlPanelEntity] = [AmcCentralPanel(coordinator)]
    entities.extend(
        AmcPartitionPanel(coordinator, partition.ref) for partition in coordinator.data.partitions
    )
    async_add_entities(entities)


def default_away(coordinator: AmcCoordinator) -> list[str]:
    """Return the partitions armed by "away" when the user chose none: group 0."""
    groups = [p for p in coordinator.data.partitions if p.ref.kind is PartitionKind.GROUP]
    return [groups[0].key] if groups else []


class AmcPanel(AmcEntity, AlarmControlPanelEntity):
    """Code handling and command plumbing shared by every panel."""

    def __init__(self, coordinator: AmcCoordinator, key: str) -> None:
        """Read the code options of the entry."""
        super().__init__(coordinator, key)
        options = coordinator.config_entry.options
        self._code: str | None = options.get(CONF_CODE) or None
        user_index = options.get(CONF_USER_INDEX)
        self._user_index = int(user_index) if user_index is not None else None
        capabilities = coordinator.client.capabilities
        self._central_checks_code = bool(capabilities and capabilities.requires_user_pin)
        if self._code is not None:
            # A stored code is always asked before disarming, even when the
            # central checks it too: storing it must not make disarming free.
            self._attr_code_format = CodeFormat.NUMBER if self._code.isdigit() else CodeFormat.TEXT
            self._attr_code_arm_required = options.get(CONF_CODE_ARM_REQUIRED, True)
        elif self._central_checks_code:
            # The central needs a PIN and none is stored: ask for it every time.
            self._attr_code_format = CodeFormat.NUMBER
            self._attr_code_arm_required = True
        else:
            self._attr_code_format = None
            self._attr_code_arm_required = False

    def _auth(self, code: str | None, *, arming: bool) -> UserAuth | None:
        """Check the code, then build the PIN the central checks, if it needs one."""
        if self._code is not None:
            if not (arming and not self._attr_code_arm_required) and code != self._code:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="invalid_code"
                )
            pin: str | None = self._code
        else:
            pin = code
        if not self._central_checks_code:
            return None
        if not pin:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="code_required")
        return UserAuth(pin, self._user_index)

    async def _send(self, command: Callable[[], Awaitable[None]]) -> None:
        try:
            await command()
        except AmcConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_connected"
            ) from err
        except AmcCommandError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err


class AmcPartitionPanel(AmcPanel):
    """A group or an area, armed and disarmed on its own."""

    _attr_supported_features = AlarmControlPanelEntityFeature.ARM_AWAY

    def __init__(self, coordinator: AmcCoordinator, ref: PartitionRef) -> None:
        """Bind the panel to a partition."""
        super().__init__(coordinator, ref.key)
        self._ref = ref
        partition = coordinator.data.partition(ref)
        self._attr_translation_key = ref.kind.value
        self._attr_translation_placeholders = {"name": partition.name if partition else ref.key}

    @property
    @override
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Return the state of the partition."""
        partition = self.coordinator.data.partition(self._ref)
        return _STATES[partition.arm_state] if partition else None

    @override
    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        """Arm the partition."""
        auth = self._auth(code, arming=True)
        await self._send(lambda: self.coordinator.client.arm(self._ref, auth))

    @override
    async def async_alarm_disarm(self, code: str | None = None) -> None:
        """Disarm the partition."""
        auth = self._auth(code, arming=False)
        await self._send(lambda: self.coordinator.client.disarm(self._ref, auth))


class AmcCentralPanel(AmcPanel):
    """The central as a whole; away, home and night map to sets of partitions."""

    _attr_name = None

    def __init__(self, coordinator: AmcCoordinator) -> None:
        """Read which partitions each mode arms."""
        super().__init__(coordinator, "central")
        options = coordinator.config_entry.options
        modes = {
            AlarmControlPanelState.ARMED_AWAY: options.get(
                CONF_AWAY_PARTITIONS, default_away(coordinator)
            ),
            AlarmControlPanelState.ARMED_NIGHT: options.get(CONF_NIGHT_PARTITIONS, []),
            AlarmControlPanelState.ARMED_HOME: options.get(CONF_HOME_PARTITIONS, []),
        }
        self._modes = {
            state: [PartitionRef.from_key(key) for key in keys]
            for state, keys in modes.items()
            if keys
        }
        features = AlarmControlPanelEntityFeature(0)
        for state, flag in (
            (AlarmControlPanelState.ARMED_AWAY, AlarmControlPanelEntityFeature.ARM_AWAY),
            (AlarmControlPanelState.ARMED_NIGHT, AlarmControlPanelEntityFeature.ARM_NIGHT),
            (AlarmControlPanelState.ARMED_HOME, AlarmControlPanelEntityFeature.ARM_HOME),
        ):
            if state in self._modes:
                features |= flag
        self._attr_supported_features = features

    @property
    @override
    def alarm_state(self) -> AlarmControlPanelState | None:
        """Derive the state from the partitions and the mode mapping."""
        partitions = self.coordinator.data.partitions
        if any(p.arm_state is ArmState.TRIGGERED for p in partitions):
            return AlarmControlPanelState.TRIGGERED
        armed = {p.ref for p in partitions if p.arm_state in _ARMED}
        arming = {p.ref for p in partitions if p.arm_state is ArmState.ARMING}
        for state, refs in self._modes.items():
            if set(refs) <= armed:
                return AlarmControlPanelState.ARMING if arming & set(refs) else state
        if armed:
            return AlarmControlPanelState.ARMED_CUSTOM_BYPASS
        return AlarmControlPanelState.DISARMED

    async def _arm_mode(self, state: AlarmControlPanelState, code: str | None) -> None:
        auth = self._auth(code, arming=True)
        client = self.coordinator.client
        for ref in self._modes.get(state, []):
            await self._send(partial(client.arm, ref, auth))

    @override
    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        """Arm the partitions mapped to away."""
        await self._arm_mode(AlarmControlPanelState.ARMED_AWAY, code)

    @override
    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        """Arm the partitions mapped to home."""
        await self._arm_mode(AlarmControlPanelState.ARMED_HOME, code)

    @override
    async def async_alarm_arm_night(self, code: str | None = None) -> None:
        """Arm the partitions mapped to night."""
        await self._arm_mode(AlarmControlPanelState.ARMED_NIGHT, code)

    @override
    async def async_alarm_disarm(self, code: str | None = None) -> None:
        """Disarm every armed partition."""
        auth = self._auth(code, arming=False)
        client = self.coordinator.client
        for partition in self.coordinator.data.partitions:
            if partition.arm_state in _ARMED:
                await self._send(partial(client.disarm, partition.ref, auth))
