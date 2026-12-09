"""Exceptions raised by the AMC cloud client."""


class AmcError(Exception):
    """Base class for every error raised by the client."""


class AmcConnectionError(AmcError):
    """The cloud could not be reached, or the connection dropped."""


class AmcProtocolError(AmcError):
    """The cloud sent something the client cannot make sense of."""


class AmcAuthError(AmcError):
    """The cloud rejected the account email or password."""


class AmcRateLimitedError(AmcError):
    """The cloud is rate limiting logins; the credentials may be fine."""

    def __init__(self, message: str, retry_after: float) -> None:
        """Store how long to wait before the next attempt."""
        super().__init__(message)
        self.retry_after = retry_after


class AmcCentralError(AmcError):
    """The cloud answered, but the central is not usable."""


class AmcCentralAuthError(AmcCentralError):
    """The cloud rejected the central username or password ("wrong login")."""


class AmcCentralUnavailableError(AmcCentralError):
    """The central is not connected to the cloud ("not available")."""


class AmcCentralNotFoundError(AmcCentralError):
    """The cloud answered without the requested central."""


class UnsupportedProtocolError(AmcError):
    """The central speaks a protocol version this client does not implement."""

    def __init__(self, version: int) -> None:
        """Store the unsupported version."""
        super().__init__(f"AMC protocol version {version} is not supported yet")
        self.version = version


class AmcCommandError(AmcError):
    """A command could not be built or sent."""
