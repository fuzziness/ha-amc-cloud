"""Async client for AMC Elettronica alarm centrals through the AMC cloud.

This package must not import Home Assistant: it is a standalone library that
happens to ship inside the integration (see tests/test_boundaries.py).
"""

from .client import AmcCloudClient, Timings, validate_account
from .errors import (
    AmcAuthError,
    AmcCentralAuthError,
    AmcCentralError,
    AmcCentralNotFoundError,
    AmcCentralUnavailableError,
    AmcCommandError,
    AmcConnectionError,
    AmcError,
    AmcProtocolError,
    AmcRateLimitedError,
    UnsupportedProtocolError,
)
from .models import (
    WHOLE_CENTRAL,
    ArmState,
    CentralCredentials,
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
from .protocols import Capabilities, supported_versions

__all__ = [
    "WHOLE_CENTRAL",
    "AmcAuthError",
    "AmcCentralAuthError",
    "AmcCentralError",
    "AmcCentralNotFoundError",
    "AmcCentralUnavailableError",
    "AmcCloudClient",
    "AmcCommandError",
    "AmcConnectionError",
    "AmcError",
    "AmcProtocolError",
    "AmcRateLimitedError",
    "ArmState",
    "Capabilities",
    "CentralCredentials",
    "CentralSnapshot",
    "Partition",
    "PartitionKind",
    "PartitionRef",
    "SystemItem",
    "SystemItemKind",
    "Target",
    "Timings",
    "UnsupportedProtocolError",
    "UserAuth",
    "WholeCentral",
    "Zone",
    "supported_versions",
    "validate_account",
]
