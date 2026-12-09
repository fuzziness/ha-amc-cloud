"""Protocol version 1 (``amcProtoVer`` 1 or missing), e.g. X412 with firmware 3.73.

Layout of the central document (``data`` sections, matched by their ``index``
field, not by position):

    0 groups  1 areas  2 zones  3 outputs  4 system status  5 notifications

Every entry carries a ``states`` object of flags, documented in
docs/protocol.md. Observed on an X412/3.73:

- groups and areas: ``bit_on`` is armed; ``anomaly`` with ``bit_notReady``
  means a zone of the partition is not at rest, so it is not ready to arm;
- zones: ``bit_on`` is included (0 = bypassed), ``bit_armed`` means part of an
  armed partition, ``bit_opened`` is open or active (motion), and ``anomaly``
  always comes with it; an ``anomaly`` without ``bit_opened`` is read as a fault
  (never observed yet).
"""

from collections.abc import Iterable, Mapping
from typing import Any, Final

from ..models import (
    ArmState,
    CentralSnapshot,
    Partition,
    PartitionKind,
    PartitionRef,
    SystemItem,
    SystemItemKind,
    Target,
    UserAuth,
    WholeCentral,
    Zone,
)
from .base import Capabilities, parse_model_firmware

SECTION_GROUPS: Final = 0
SECTION_AREAS: Final = 1
SECTION_ZONES: Final = 2
SECTION_OUTPUTS: Final = 3
SECTION_SYSTEM: Final = 4
SECTION_NOTIFICATIONS: Final = 5

_PARTITION_SECTIONS: Final = {
    PartitionKind.GROUP: SECTION_GROUPS,
    PartitionKind.AREA: SECTION_AREAS,
}
_SECTION_KINDS: Final = {section: kind for kind, section in _PARTITION_SECTIONS.items()}

# Observed on an X412/3.73; names are localised by the central, so match by index.
_SYSTEM_KINDS: Final = {
    0: SystemItemKind.GSM_SIGNAL,
    1: SystemItemKind.BATTERY,
    2: SystemItemKind.POWER,
    3: SystemItemKind.PHONE_LINE,
    4: SystemItemKind.PANEL_TAMPER,
    5: SystemItemKind.LINE_TAMPER,
    6: SystemItemKind.PERIPHERALS,
    7: SystemItemKind.CONNECTIONS,
    8: SystemItemKind.WIRELESS,
}
_LEVEL_KINDS: Final = {SystemItemKind.GSM_SIGNAL, SystemItemKind.BATTERY}

# Levels (GSM signal, battery) are reported on a 0..15 scale.
_LEVEL_SCALE: Final = 15

_STATE_ARM: Final = 1
_STATE_DISARM: Final = None


def _flag(states: Mapping[str, Any], key: str) -> bool:
    value = states.get(key)
    try:
        return int(value or 0) > 0
    except TypeError, ValueError:
        return bool(value)


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _section(raw: Mapping[str, Any], index: int) -> list[Mapping[str, Any]]:
    data = raw.get("data")
    if not isinstance(data, list):
        return []
    for section in data:
        if isinstance(section, Mapping) and _int(section.get("index")) == index:
            items = section.get("list")
            if isinstance(items, list):
                return [item for item in items if isinstance(item, Mapping)]
    return []


def _entries(
    raw: Mapping[str, Any], section: int
) -> Iterable[tuple[int, str, Mapping[str, Any], Mapping[str, Any]]]:
    for item in _section(raw, section):
        index = _int(item.get("index"))
        states = item.get("states")
        if index is None or not isinstance(states, Mapping):
            continue
        if not _flag(states, "bit_showHide"):
            continue
        name = str(item.get("name") or "").strip() or f"#{index}"
        yield index, name, states, item


def _filter_memberships(item: Mapping[str, Any]) -> set[str]:
    """Partitions listed in ``filters`` (older replies list the ancestors there)."""
    keys: set[str] = set()
    filters = item.get("filters")
    if not isinstance(filters, list):
        return keys
    for value in filters:
        section, _, index = str(value).partition(".")
        section_index = _int(section)
        if section_index is None:
            continue
        kind = _SECTION_KINDS.get(section_index)
        if kind is not None and (position := _int(index)) is not None:
            keys.add(PartitionRef(kind, position).key)
    return keys


def _children(item: Mapping[str, Any]) -> set[int]:
    """Indexes of the children of a group or area: ``sonIDs`` is a bit mask."""
    mask = _int(item.get("sonIDs")) or 0
    return {bit for bit in range(mask.bit_length()) if mask >> bit & 1}


def _memberships(raw: Mapping[str, Any]) -> dict[int, frozenset[str]]:
    """Map each zone index to the keys of the groups and areas containing it.

    Groups contain areas and areas contain zones, through ``sonIDs``; replies
    seen in 2022 also listed the ancestors of a zone in its ``filters``.
    """
    areas_of_zone: dict[int, set[int]] = {}
    for area_index, _, _, area in _entries(raw, SECTION_AREAS):
        for zone_index in _children(area):
            areas_of_zone.setdefault(zone_index, set()).add(area_index)
    groups_of_area: dict[int, set[int]] = {}
    for group_index, _, _, group in _entries(raw, SECTION_GROUPS):
        for area_index in _children(group):
            groups_of_area.setdefault(area_index, set()).add(group_index)
    result: dict[int, frozenset[str]] = {}
    for zone_index, _, _, zone in _entries(raw, SECTION_ZONES):
        keys = _filter_memberships(zone)
        for area_index in areas_of_zone.get(zone_index, ()):
            keys.add(PartitionRef(PartitionKind.AREA, area_index).key)
            keys.update(
                PartitionRef(PartitionKind.GROUP, group_index).key
                for group_index in groups_of_area.get(area_index, ())
            )
        keys.discard(f"zone_{zone_index}")
        result[zone_index] = frozenset(keys)
    return result


def _level(states: Mapping[str, Any]) -> int | None:
    progress = _int(states.get("progress"))
    if progress is None or progress < 0:
        return None
    return round(min(progress, _LEVEL_SCALE) * 100 / _LEVEL_SCALE)


class ProtocolV1:
    """Adapter for protocol version 1."""

    @property
    def version(self) -> int:
        """Return the protocol version."""
        return 1

    @property
    def capabilities(self) -> Capabilities:
        """Version 1 needs no user PIN and supports whole-central commands."""
        return Capabilities(requires_user_pin=False, whole_central_command=True)

    def parse(self, central_id: str, raw: Mapping[str, Any]) -> CentralSnapshot:
        """Build a snapshot from a version 1 central document."""
        model, firmware = parse_model_firmware(raw.get("status"))
        partitions = tuple(
            self._partition(kind, index, name, states)
            for kind, section in _PARTITION_SECTIONS.items()
            for index, name, states, _ in _entries(raw, section)
        )
        memberships = _memberships(raw)
        zones = tuple(
            Zone(
                index=index,
                name=name,
                open=_flag(states, "bit_opened"),
                alarm=_flag(states, "redalert"),
                fault=_flag(states, "anomaly") and not _flag(states, "bit_opened"),
                bypassed=not _flag(states, "bit_on"),
                armed=_flag(states, "bit_armed") and _flag(states, "bit_on"),
                partitions=memberships.get(index, frozenset()),
            )
            for index, name, states, _ in _entries(raw, SECTION_ZONES)
        )
        system = tuple(
            SystemItem(
                index=index,
                kind=(kind := _SYSTEM_KINDS.get(index, SystemItemKind.UNKNOWN)),
                name=name,
                fault=_flag(states, "anomaly") or _flag(states, "redalert"),
                level=_level(states) if kind in _LEVEL_KINDS else None,
            )
            for index, name, states, _ in _entries(raw, SECTION_SYSTEM)
        )
        return CentralSnapshot(
            central_id=central_id,
            name=str(raw.get("realName") or "").strip() or model or "AMC",
            model=model,
            firmware=firmware,
            protocol_version=self.version,
            partitions=partitions,
            zones=zones,
            system=system,
        )

    @staticmethod
    def _partition(
        kind: PartitionKind, index: int, name: str, states: Mapping[str, Any]
    ) -> Partition:
        armed = _flag(states, "bit_on")
        alarm = _flag(states, "redalert")
        if armed and alarm:
            arm_state = ArmState.TRIGGERED
        elif armed:
            arm_state = ArmState.ARMED
        else:
            arm_state = ArmState.DISARMED
        return Partition(
            ref=PartitionRef(kind, index),
            name=name,
            arm_state=arm_state,
            alarm=alarm,
            fault=_flag(states, "anomaly"),
            ready=not _flag(states, "bit_notReady"),
        )

    def set_state_fields(
        self, target: Target, *, arm: bool, auth: UserAuth | None
    ) -> dict[str, Any]:
        """Return group, index and state; version 1 sends no user PIN."""
        state = _STATE_ARM if arm else _STATE_DISARM
        if isinstance(target, WholeCentral):
            return {"group": -1, "index": -1, "state": state}
        return {
            "group": _PARTITION_SECTIONS[target.kind],
            "index": target.index,
            "state": state,
        }
