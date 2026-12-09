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
from types import MappingProxyType
from typing import Any, Final

from ..errors import AmcProtocolError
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

# Levels (GSM signal, battery) are reported on a 0..15 scale; the AMC Plus app
# shows them as a percentage rounded down.
_LEVEL_SCALE: Final = 15

# JSON booleans: the cloud silently ignores 1 and null (tested on X412/3.73).
_STATE_ARM: Final = True
_STATE_DISARM: Final = False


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
    for section in data if isinstance(data, list) else ():
        if isinstance(section, Mapping) and _int(section.get("index")) == index:
            items = section.get("list")
            if isinstance(items, list):
                if index in _SECTION_KINDS and not all(isinstance(item, Mapping) for item in items):
                    raise AmcProtocolError("invalid partition list")
                return [item for item in items if isinstance(item, Mapping)]
    if index in _SECTION_KINDS:
        raise AmcProtocolError("missing partition section")
    return []


def _entries(
    raw: Mapping[str, Any], section: int
) -> Iterable[tuple[int, str, Mapping[str, Any], Mapping[str, Any]]]:
    for item in _section(raw, section):
        index = _int(item.get("index"))
        states = item.get("states")
        if section in _SECTION_KINDS and (
            index is None
            or not isinstance(states, Mapping)
            or states.get("bit_showHide") not in (0, 1, "0", "1")
        ):
            raise AmcProtocolError("invalid partition entry")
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


def _children(item: Mapping[str, Any]) -> Iterable[int]:
    """Indexes of the children of a group or area: ``sonIDs`` is a bit mask."""
    mask = _int(item.get("sonIDs")) or 0
    return (bit for bit in range(mask.bit_length()) if mask >> bit & 1)


def _level(states: Mapping[str, Any]) -> int | None:
    progress = _int(states.get("progress"))
    if progress is None or progress < 0:
        return None
    return min(progress, _LEVEL_SCALE) * 100 // _LEVEL_SCALE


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
        partitions: list[Partition] = []
        groups_by_area: dict[int, set[str]] = {}
        for index, name, states, group in _entries(raw, SECTION_GROUPS):
            partition = self._partition(PartitionKind.GROUP, index, name, states)
            partitions.append(partition)
            for area_index in _children(group):
                groups_by_area.setdefault(area_index, set()).add(partition.key)

        parents_by_zone: dict[int, set[str]] = {}
        for index, name, states, area in _entries(raw, SECTION_AREAS):
            partition = self._partition(PartitionKind.AREA, index, name, states)
            partitions.append(partition)
            parents = {partition.key, *groups_by_area.get(index, ())}
            for zone_index in _children(area):
                parents_by_zone.setdefault(zone_index, set()).update(parents)
        zones = {
            index: Zone(
                index=index,
                name=name,
                open=_flag(states, "bit_opened"),
                alarm=_flag(states, "redalert"),
                fault=_flag(states, "anomaly") and not _flag(states, "bit_opened"),
                bypassed=not _flag(states, "bit_on"),
                armed=_flag(states, "bit_armed") and _flag(states, "bit_on"),
                partitions=frozenset(_filter_memberships(zone)).union(
                    parents_by_zone.get(index, ())
                ),
            )
            for index, name, states, zone in _entries(raw, SECTION_ZONES)
        }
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
            partitions=tuple(partitions),
            zones_by_index=MappingProxyType(zones),
            system=system,
        )

    @staticmethod
    def _partition(
        kind: PartitionKind, index: int, name: str, states: Mapping[str, Any]
    ) -> Partition:
        if states.get("bit_on") not in (0, 1, "0", "1"):
            raise AmcProtocolError("invalid partition arm state")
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
