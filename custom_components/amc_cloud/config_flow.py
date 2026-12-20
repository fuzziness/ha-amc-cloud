"""Config flow: cloud account, then central; reauth, reconfigure, options."""

from collections.abc import Mapping
import logging
import re
from typing import Any, override

from homeassistant.config_entries import (
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_CODE, CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio

from . import create_client
from .alarm_control_panel import default_away
from .client import (
    AmcAuthError,
    AmcCentralAuthError,
    AmcCentralNotFoundError,
    AmcCentralUnavailableError,
    AmcError,
    AmcRateLimitedError,
    CentralSnapshot,
    Timings,
    UnsupportedProtocolError,
    validate_account,
)
from .const import (
    CONF_AWAY_PARTITIONS,
    CONF_CENTRAL_ID,
    CONF_CENTRAL_PASSWORD,
    CONF_CENTRAL_USERNAME,
    CONF_CODE_ARM_REQUIRED,
    CONF_DISCONNECT_GRACE,
    CONF_HOME_PARTITIONS,
    CONF_NIGHT_PARTITIONS,
    CONF_USER_INDEX,
    CONTRIBUTING_URL,
    DOMAIN,
)
from .coordinator import AmcConfigEntry

_LOGGER = logging.getLogger(__name__)

_CENTRAL_ID = re.compile(r"^[0-9A-F]{32}$")
_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        probatio.Required(probatio.Secret(CONF_PASSWORD)): _PASSWORD,
    }
)
STEP_CENTRAL_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_CENTRAL_ID): str,
        probatio.Required(CONF_CENTRAL_USERNAME): str,
        probatio.Required(probatio.Secret(CONF_CENTRAL_PASSWORD)): _PASSWORD,
    }
)
STEP_REAUTH_SCHEMA = probatio.Schema(
    {
        probatio.Required(probatio.Secret(CONF_PASSWORD)): _PASSWORD,
        probatio.Required(probatio.Secret(CONF_CENTRAL_PASSWORD)): _PASSWORD,
    }
)
STEP_RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
        ),
        probatio.Required(probatio.Secret(CONF_PASSWORD)): _PASSWORD,
        probatio.Required(CONF_CENTRAL_USERNAME): str,
        probatio.Required(probatio.Secret(CONF_CENTRAL_PASSWORD)): _PASSWORD,
    }
)


class _UnsupportedProtocolError(Exception):
    def __init__(self, version: int) -> None:
        self.version = version


class AmcCloudConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a central reachable through the AMC cloud."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with no account."""
        self._account: dict[str, Any] = {}

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: AmcConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return AmcOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the AMC cloud account (the one used in the AMC Plus app)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await validate_account(
                    async_get_clientsession(self.hass),
                    user_input[CONF_EMAIL],
                    user_input[CONF_PASSWORD],
                )
            except AmcAuthError:
                errors["base"] = "invalid_auth"
            except AmcRateLimitedError:
                errors["base"] = "rate_limited"
            except AmcError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error while logging in")
                errors["base"] = "unknown"
            else:
                self._account = user_input
                return await self.async_step_central()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(STEP_USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_central(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the central id and the central credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            central_id = re.sub(r"\s", "", user_input[CONF_CENTRAL_ID]).upper()
            if not _CENTRAL_ID.match(central_id):
                errors[CONF_CENTRAL_ID] = "invalid_central_id"
            else:
                await self.async_set_unique_id(central_id)
                self._abort_if_unique_id_configured()
                data = {**self._account, **user_input, CONF_CENTRAL_ID: central_id}
                try:
                    snapshot = await self._async_connect(data, errors)
                except _UnsupportedProtocolError as err:
                    return self._abort_unsupported(err.version)
                if snapshot is not None:
                    return self.async_create_entry(title=snapshot.name, data=data)
        return self.async_show_form(
            step_id="central",
            data_schema=self.add_suggested_values_to_schema(STEP_CENTRAL_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication after the cloud rejected the credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the passwords again."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            try:
                snapshot = await self._async_connect(data, errors)
            except _UnsupportedProtocolError as err:
                return self._abort_unsupported(err.version)
            if snapshot is not None:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"name": entry.title},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change account or central credentials; the central stays the same."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, **user_input}
            try:
                snapshot = await self._async_connect(data, errors)
            except _UnsupportedProtocolError as err:
                return self._abort_unsupported(err.version)
            if snapshot is not None:
                return self.async_update_reload_and_abort(entry, data=data)
        suggested = {
            CONF_EMAIL: entry.data[CONF_EMAIL],
            CONF_CENTRAL_USERNAME: entry.data[CONF_CENTRAL_USERNAME],
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(STEP_RECONFIGURE_SCHEMA, suggested),
            errors=errors,
        )

    async def _async_connect(
        self, data: dict[str, Any], errors: dict[str, str]
    ) -> CentralSnapshot | None:
        """Connect once to check everything; fill ``errors`` on failure."""
        client = create_client(self.hass, data)
        try:
            return await client.connect()
        except AmcAuthError:
            errors["base"] = "invalid_auth"
        except AmcCentralAuthError:
            errors["base"] = "invalid_central_auth"
        except AmcCentralNotFoundError:
            errors["base"] = "central_not_found"
        except AmcCentralUnavailableError:
            errors["base"] = "central_unavailable"
        except AmcRateLimitedError:
            errors["base"] = "rate_limited"
        except UnsupportedProtocolError as err:
            raise _UnsupportedProtocolError(err.version) from err
        except AmcError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while connecting to the central")
            errors["base"] = "unknown"
        finally:
            await client.close()
        return None

    def _abort_unsupported(self, version: int) -> ConfigFlowResult:
        return self.async_abort(
            reason="unsupported_protocol",
            description_placeholders={"version": str(version), "url": CONTRIBUTING_URL},
        )


class AmcOptionsFlow(OptionsFlowWithReload):
    """Codes, mode mappings and connection settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        entry: AmcConfigEntry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        coordinator = entry.runtime_data
        partitions = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=p.key, label=f"{p.name} ({p.ref.kind})")
                    for p in coordinator.data.partitions
                ],
                multiple=True,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
        fields: dict[Any, Any] = {
            probatio.Optional(probatio.Secret(CONF_CODE)): _PASSWORD,
            probatio.Optional(CONF_CODE_ARM_REQUIRED, default=True): BooleanSelector(),
            probatio.Optional(CONF_AWAY_PARTITIONS, default=default_away(coordinator)): partitions,
            probatio.Optional(CONF_HOME_PARTITIONS, default=[]): partitions,
            probatio.Optional(CONF_NIGHT_PARTITIONS, default=[]): partitions,
            probatio.Optional(
                CONF_DISCONNECT_GRACE, default=Timings().disconnect_grace
            ): NumberSelector(
                NumberSelectorConfig(
                    min=0, max=300, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="s"
                )
            ),
        }
        capabilities = coordinator.client.capabilities
        if capabilities is not None and capabilities.requires_user_pin:
            fields[probatio.Optional(CONF_USER_INDEX)] = NumberSelector(
                NumberSelectorConfig(min=0, max=255, step=1, mode=NumberSelectorMode.BOX)
            )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(fields), dict(entry.options)
            ),
        )
