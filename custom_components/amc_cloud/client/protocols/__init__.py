"""Protocol adapters, one per ``amcProtoVer``.

To add a version: implement :class:`CentralProtocol` in ``vN.py``, register it
below, add fixtures under ``tests/fixtures/vN/`` and make the contract tests
pass. See CONTRIBUTING.md, "Adding a protocol version".
"""

from .base import (
    Capabilities,
    CentralProtocol,
    get_protocol,
    protocol_version,
    register,
    supported_versions,
)
from .v1 import ProtocolV1

register(ProtocolV1())

__all__ = [
    "Capabilities",
    "CentralProtocol",
    "get_protocol",
    "protocol_version",
    "register",
    "supported_versions",
]
