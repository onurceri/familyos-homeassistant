"""The FamilyOS integration: a family's calendar, shopping lists, tasks and chores in Home Assistant."""

from familyos import FamilyOS
from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import CONF_ACT_FOR, DOMAIN
from .coordinator import FamilyOSConfigEntry, FamilyOSCoordinator
from .services import async_setup_services

PLATFORMS = [Platform.CALENDAR, Platform.SENSOR, Platform.TODO]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the services."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FamilyOSConfigEntry) -> bool:
    """Connect to FamilyOS and set up the entities."""
    client = FamilyOS(
        entry.data[CONF_URL],
        entry.data[CONF_API_KEY],
        session=async_get_clientsession(hass),
        on_behalf_of=entry.options.get(CONF_ACT_FOR) or None,
    )
    coordinator = FamilyOSCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    _adopt_instance_id(hass, entry, coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _adopt_instance_id(hass: HomeAssistant, entry: FamilyOSConfigEntry, coordinator: FamilyOSCoordinator) -> None:
    """A connection made before FamilyOS named its installation takes that name as its unique ID once it is known."""
    instance_id = coordinator.data.discovery.instance_id
    if (
        entry.unique_id is None
        and instance_id
        and hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, instance_id) is None
    ):
        hass.config_entries.async_update_entry(entry, unique_id=instance_id)


async def async_migrate_entry(hass: HomeAssistant, entry: FamilyOSConfigEntry) -> bool:
    """Move an older connection on: its unique ID was its address, and its polling interval is no longer an option."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        options = {name: value for name, value in entry.options.items() if name != "scan_interval"}
        hass.config_entries.async_update_entry(entry, options=options, unique_id=None, minor_version=2)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FamilyOSConfigEntry) -> bool:
    """Unload the entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
