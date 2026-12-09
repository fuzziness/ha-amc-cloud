"""Domain model of a central, independent of the protocol version.

Protocol adapters (see ``protocols/``) turn the raw cloud document into these
objects; the Home Assistant integration only ever sees these.
"""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any


class ArmState(StrEnum):
    """Normalised arm state of a partition."""

    DISARMED = "disarmed"
    ARMING = "arming"
    ARMED = "armed"
    TRIGGERED = "triggered"


class PartitionKind(StrEnum):
    """What a partition is on the central: a group or an area."""

    GROUP = "group"
    AREA = "area"


class SystemItemKind(StrEnum):
    """Known entries of the system status section."""

    GSM_SIGNAL = "gsm_signal"
    BATTERY = "battery"
    POWER = "power"
    PHONE_LINE = "phone_line"
    PANEL_TAMPER = "panel_tamper"
    LINE_TAMPER = "line_tamper"
    PERIPHERALS = "peripherals"
    CONNECTIONS = "connections"
    WIRELESS = "wireless"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class PartitionRef:
    """Reference to a group or area, used to target commands."""

    kind: PartitionKind
    index: int

    @property
    def key(self) -> str:
        """Return a stable key such as ``group_0``."""
        return f"{self.kind}_{self.index}"

    @classmethod
    def from_key(cls, key: str) -> PartitionRef:
        """Parse a key produced by :attr:`key`."""
        kind, _, index = key.rpartition("_")
        return cls(PartitionKind(kind), int(index))


@dataclass(frozen=True, slots=True)
class WholeCentral:
    """Target every partition of the central at once."""


WHOLE_CENTRAL = WholeCentral()

type Target = PartitionRef | WholeCentral


@dataclass(frozen=True, slots=True)
class Partition:
    """A group or area that can be armed on its own."""

    ref: PartitionRef
    name: str
    arm_state: ArmState
    alarm: bool
    fault: bool
    """Some zone of the partition is not at rest (open, active or faulty)."""
    ready: bool
    """The partition can be armed now."""

    @property
    def key(self) -> str:
        """Return the stable key of the partition."""
        return self.ref.key


@dataclass(frozen=True, slots=True)
class Zone:
    """A detector input (ingresso)."""

    index: int
    name: str
    open: bool
    """Open or active: a door or window open, motion detected."""
    alarm: bool
    fault: bool
    """A problem other than being open (e.g. tamper)."""
    bypassed: bool
    armed: bool
    """Part of an armed partition."""
    partitions: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class SystemItem:
    """An entry of the system status section (power, battery, GSM, ...)."""

    index: int
    kind: SystemItemKind
    name: str
    fault: bool
    level: int | None = None


@dataclass(frozen=True, slots=True)
class CentralSnapshot:
    """Everything known about a central at one moment."""

    central_id: str
    name: str
    model: str | None
    firmware: str | None
    protocol_version: int
    partitions: tuple[Partition, ...] = ()
    zones_by_index: MappingProxyType[int, Zone] = field(
        default_factory=lambda: MappingProxyType({}), hash=False
    )
    system: tuple[SystemItem, ...] = ()

    def partition(self, ref: PartitionRef) -> Partition | None:
        """Return the partition matching ``ref``, if any."""
        return next((p for p in self.partitions if p.ref == ref), None)

    @property
    def zones(self) -> tuple[Zone, ...]:
        """Return the zones in the order reported by the central."""
        return tuple(self.zones_by_index.values())

    def zone(self, index: int) -> Zone | None:
        """Return the zone with the given index, if any."""
        return self.zones_by_index.get(index)

    def system_item(self, index: int) -> SystemItem | None:
        """Return the system status entry with the given index, if any."""
        return next((s for s in self.system if s.index == index), None)

    def as_dict(self) -> dict[str, Any]:
        """Export the snapshot for diagnostics without exposing internal indexes."""
        return {
            "central_id": self.central_id,
            "name": self.name,
            "model": self.model,
            "firmware": self.firmware,
            "protocol_version": self.protocol_version,
            "partitions": [asdict(partition) for partition in self.partitions],
            "zones": [asdict(zone) for zone in self.zones_by_index.values()],
            "system": [asdict(item) for item in self.system],
        }


@dataclass(frozen=True, slots=True)
class CentralCredentials:
    """How the cloud identifies and authorises access to a central."""

    central_id: str
    username: str
    password: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class UserAuth:
    """Central user code, needed by some protocol versions to arm or disarm."""

    pin: str = field(repr=False)
    user_index: int | None = None
