"""Constants of the AMC Cloud integration."""

from typing import Final

DOMAIN: Final = "amc_cloud"
MANUFACTURER: Final = "AMC Elettronica"

CONF_CENTRAL_ID: Final = "central_id"
CONF_CENTRAL_USERNAME: Final = "central_username"
CONF_CENTRAL_PASSWORD: Final = "central_password"

# Options
CONF_CODE_ARM_REQUIRED: Final = "code_arm_required"
CONF_DISCONNECT_GRACE: Final = "disconnect_grace"
CONF_USER_INDEX: Final = "user_index"
CONF_AWAY_PARTITIONS: Final = "away_partitions"
CONF_HOME_PARTITIONS: Final = "home_partitions"
CONF_NIGHT_PARTITIONS: Final = "night_partitions"

CONTRIBUTING_URL: Final = (
    "https://github.com/fuzziness/ha-amc-cloud/blob/main/CONTRIBUTING.md#adding-a-protocol-version"
)
