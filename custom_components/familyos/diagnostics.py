"""Diagnostics: what the integration knows, with the address and the key left out and no family content."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant

from .const import CONF_ACT_FOR
from .coordinator import FamilyOSConfigEntry

TO_REDACT = {CONF_API_KEY, CONF_URL, CONF_ACT_FOR, "unique_id"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: FamilyOSConfigEntry) -> dict[str, Any]:
    """The connection and the shape of what was read: versions, what the key may do, and how much of each."""
    coordinator = entry.runtime_data
    data = coordinator.data
    return {
        "entry": async_redact_data(
            {"unique_id": entry.unique_id, "data": dict(entry.data), "options": dict(entry.options)}, TO_REDACT
        ),
        "last_update_success": coordinator.last_update_success,
        "familyos": {
            "version": data.discovery.family_os,
            "api": data.discovery.api,
            "extensions": {extension.id: extension.enabled for extension in data.discovery.extensions},
            "operations": sorted(operation.name for operation in data.discovery.operations),
            "acts_for": len(data.discovery.acts_for),
            "time_zone": data.discovery.time_zone,
        },
        "features": sorted(data.features),
        "counts": {
            "occurrences": len(data.occurrences),
            "shopping_lists": len(data.shopping_lists),
            "tasks": len(data.tasks),
            "chores": len(data.chores),
            "drafts": len(data.drafts),
        },
    }
