"""Setting up, moving an older connection on, and diagnostics."""

import json
import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from homeassistant.components.diagnostics import REDACTED
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.familyos.const import DOMAIN

from .common import INSTANCE, KEY, URL, discovery, make_entry


def _old_entry(**options: object) -> MockConfigEntry:
    """A connection made by 0.2: its unique ID is its address and it has a polling interval."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="FamilyOS (famos.test:3000)",
        unique_id=URL,
        data={"url": URL, "api_key": KEY},
        options=options,
        minor_version=1,
    )


async def test_an_old_connection_is_moved_on(hass: HomeAssistant, client: MagicMock) -> None:
    entry = _old_entry(scan_interval=30, act_for="member_leo")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.minor_version == 2
    assert dict(entry.options) == {"act_for": "member_leo"}
    # The address is no unique ID; the installation's own ID takes its place once FamilyOS tells it.
    assert entry.unique_id == INSTANCE


async def test_an_old_connection_to_an_old_familyos_has_no_unique_id(hass: HomeAssistant, client: MagicMock) -> None:
    client.discover = AsyncMock(return_value=discovery(instance_id=None))
    entry = _old_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id is None

    # It takes the ID later, when FamilyOS has been updated.
    client.discover = AsyncMock(return_value=discovery())
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.unique_id == INSTANCE


async def test_an_instance_id_already_used_is_not_taken_twice(hass: HomeAssistant, client: MagicMock) -> None:
    make_entry().add_to_hass(hass)
    entry = make_entry(unique_id=None)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id is None


async def test_a_newer_config_version_is_not_loaded(hass: HomeAssistant, client: MagicMock) -> None:
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={"url": URL, "api_key": KEY})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


async def test_diagnostics_leave_out_the_key_the_address_and_the_family(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, entry: MockConfigEntry
) -> None:
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert result["entry"]["data"] == {"url": REDACTED, "api_key": REDACTED}
    assert result["entry"]["unique_id"] == REDACTED
    assert result["counts"] == {"occurrences": 3, "shopping_lists": 1, "tasks": 2, "chores": 3, "drafts": 0}
    assert result["familyos"]["extensions"] == {"calendar": True, "lists": True, "chores": True, "board": True}
    text = json.dumps(result)
    for private in (KEY, URL, INSTANCE, "Dentist", "Groceries", "Pay the school fee", "Take out the bins"):
        assert private not in text


def test_every_translation_key_used_is_in_the_english_texts() -> None:
    package = Path(__file__).parent.parent / "custom_components" / "familyos"
    texts = json.loads((package / "translations" / "en.json").read_text())["exceptions"]
    used = {
        key
        for path in package.glob("*.py")
        if path.name != "sensor.py"  # its keys name entities
        for key in re.findall(r'translation_key="(\w+)"', path.read_text())
    }
    assert used, "no translation keys found"
    assert used <= set(texts)
