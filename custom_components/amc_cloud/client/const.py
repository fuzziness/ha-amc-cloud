"""Cloud-level constants shared by every protocol version.

Values come from the AMC Plus Android app (3.0.4) and from live observation.
See docs/protocol.md for the evidence behind each one.
"""

from typing import Final

WS_URL: Final = "wss://service.amc-cloud.com/ws/client"
WS_TEST_URL: Final = "wss://service-test.amc-cloud.com/ws/client"

# The app sends a WebSocket ping frame every 50 s; the cloud drops idle
# sessions after about a minute.
HEARTBEAT_SECONDS: Final = 50.0

# How long to wait for the reply to a request (loginUser, getStates).
RESPONSE_TIMEOUT_SECONDS: Final = 20.0

# Full getStates as a safety net against lost patches.
RESYNC_INTERVAL_SECONDS: Final = 600.0

# Reconnection back-off (exponential, with jitter).
RECONNECT_MIN_SECONDS: Final = 5.0
RECONNECT_MAX_SECONDS: Final = 300.0

# The cloud answers "too many requests" when logins come too often: wait
# this long before trying again (learned from vermut/ha_amc_alarm).
RATE_LIMIT_BACKOFF_SECONDS: Final = 600.0

# A "please login" right after a login means something else is wrong:
# do not log in again sooner than this.
RELOGIN_GUARD_SECONDS: Final = 15.0

# Commands
CMD_LOGIN: Final = "loginUser"
CMD_GET_STATES: Final = "getStates"
CMD_SET_STATES: Final = "setStates"
CMD_APPLY_PATCH: Final = "applyPatch"
CMD_CHECK_CENTRALS: Final = "checkCentrals"

# getStates layouts
LAYOUT_FULL: Final = None
LAYOUT_LIST: Final = "list"

# Response statuses
STATUS_LOGGED: Final = "Logged"
STATUS_OK: Final = "ok"
STATUS_KO: Final = "ko"
STATUS_ERROR: Final = "error"
MESSAGE_PLEASE_LOGIN: Final = "not logged, please login"
TOO_MANY_REQUESTS: Final = "too many requests"
WRONG_LOGIN_PREFIX: Final = "wrong login"

# Central statusID values
CENTRAL_STATUS_WORKING: Final = 1
CENTRAL_STATUS_WRONG_LOGIN: Final = 0
CENTRAL_STATUS_NOT_AVAILABLE: Final = -1
