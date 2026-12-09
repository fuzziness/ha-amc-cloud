"""Interface every protocol version implements, and the version registry.

A central reports its protocol version as ``amcProtoVer`` in each getStates
reply (missing means 1, as in the AMC Plus app). The cloud session, the
WebSocket transport and the patch mechanism are the same for every version;
what changes is how the central document is laid out and which fields a
command needs. That is all an adapter has to describe.
"""

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Any, Protocol

from ..errors import AmcProtocolError, UnsupportedProtocolError
from ..models import CentralSnapshot, Target, UserAuth


@dataclass(frozen=True, slots=True)
class Capabilities:
    """What a protocol version supports or requires."""

    requires_user_pin: bool
    """Arm and disarm need the PIN (and index) of a central user."""

    whole_central_command: bool
    """The central can be armed or disarmed as a whole."""


class CentralProtocol(Protocol):
    """A protocol version: from raw document to model, from intent to payload."""

    @property
    def version(self) -> int:
        """Return the ``amcProtoVer`` this adapter implements."""

    @property
    def capabilities(self) -> Capabilities:
        """Return what this version supports or requires."""

    def parse(self, central_id: str, raw: Mapping[str, Any]) -> CentralSnapshot:
        """Build a snapshot from the raw central document.

        ``raw`` is the value under ``centrals[central_id]`` in a getStates
        reply, with every patch received since applied to it.
        """

    def set_state_fields(
        self, target: Target, *, arm: bool, auth: UserAuth | None
    ) -> dict[str, Any]:
        """Return the version-specific fields of a ``setStates`` command.

        The client adds the common fields (command, token, central
        credentials) itself.
        """


_REGISTRY: dict[int, CentralProtocol] = {}


def register(protocol: CentralProtocol) -> None:
    """Make an adapter available for its version."""
    _REGISTRY[protocol.version] = protocol


def get_protocol(version: int) -> CentralProtocol:
    """Return the adapter for ``version``, or raise UnsupportedProtocolError."""
    try:
        return _REGISTRY[version]
    except KeyError:
        raise UnsupportedProtocolError(version) from None


def supported_versions() -> tuple[int, ...]:
    """Return the protocol versions with a registered adapter."""
    return tuple(sorted(_REGISTRY))


def protocol_version(raw: Mapping[str, Any]) -> int:
    """Return the protocol version of a raw central document."""
    if "amcProtoVer" not in raw:
        return 1
    value = raw["amcProtoVer"]
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]*", value):
        try:
            return int(value)
        except ValueError as err:
            raise AmcProtocolError("invalid protocol version") from err
    if type(value) is int and value > 0:
        return value
    raise AmcProtocolError("invalid protocol version")


_MODEL_FIRMWARE = re.compile(r"(?P<model>[A-Za-z0-9-]+)/(?P<firmware>[\w.-]+)\s*$")


def parse_model_firmware(status: object) -> tuple[str | None, str | None]:
    """Extract model and firmware from a status such as ``working X412/3.73``."""
    if not isinstance(status, str):
        return None, None
    if match := _MODEL_FIRMWARE.search(status):
        return match["model"], match["firmware"]
    return None, None
