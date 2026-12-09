"""Push coordinator: relays the client's state to the entities."""

import logging
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .client import AmcCloudClient, CentralSnapshot
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

type AmcConfigEntry = ConfigEntry[AmcCoordinator]


class AmcCoordinator(DataUpdateCoordinator[CentralSnapshot]):
    """Hold the latest snapshot; the cloud pushes changes, nothing is polled."""

    config_entry: AmcConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AmcConfigEntry,
        client: AmcCloudClient,
        central_device_id: str,
    ) -> None:
        """Wrap ``client``, which must already be connected."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.client = client
        self.central_device_id = central_device_id
        assert client.snapshot is not None
        self.data = client.snapshot

    @override
    async def _async_update_data(self) -> CentralSnapshot:
        """Return the current snapshot: data only ever arrives by push."""
        return self.data

    @callback
    def async_client_changed(self) -> None:
        """Forward a change of state or availability to the entities.

        The client already logs availability changes once, so this does not
        log again (unlike ``async_set_update_error``).
        """
        snapshot = self.client.snapshot
        if self.client.available and snapshot is not None:
            self.async_set_updated_data(snapshot)
            return
        if self.last_update_success:
            self.last_update_success = False
            self.async_update_listeners()
