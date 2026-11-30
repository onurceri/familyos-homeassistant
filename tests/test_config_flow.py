"""The config flow: add, reauth and options."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from familyos import AuthenticationError, ConnectionError, FamilyOSError, ForbiddenError, TimeoutError
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.familyos.config_flow import normalize_url
from custom_components.familyos.const import DOMAIN

from .common import INSTANCE, KEY, URL, discovery, make_entry


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    return result["flow_id"]


async def test_add(hass: HomeAssistant, client: MagicMock) -> None:
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL + "/", "api_key": f" {KEY} "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "FamilyOS (famos.test:3000)"
    assert result["data"] == {"url": URL, "api_key": KEY}
    assert result["result"].unique_id == INSTANCE
    assert result["result"].state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthenticationError("no", status=401), "invalid_auth"),
        (ConnectionError("down"), "cannot_connect"),
        (TimeoutError("slow"), "cannot_connect"),
        (FamilyOSError("odd", status=500), "unsupported"),
        (ForbiddenError("no", status=403), "unsupported"),
        (RuntimeError("boom"), "unknown"),
    ],
)
async def test_errors_then_recovery(hass: HomeAssistant, client: MagicMock, error: Exception, reason: str) -> None:
    flow = await _start(hass)
    client.discover = AsyncMock(side_effect=error)
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": KEY})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}

    client.discover = AsyncMock(return_value=discovery())
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_other_api_version_is_refused(hass: HomeAssistant, client: MagicMock) -> None:
    flow = await _start(hass)
    found = discovery()
    object.__setattr__(found, "api", "v2")
    client.discover = AsyncMock(return_value=found)
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": KEY})
    assert result["errors"] == {"base": "unsupported"}


async def test_a_familyos_without_an_instance_id_has_no_unique_id(hass: HomeAssistant, client: MagicMock) -> None:
    client.discover = AsyncMock(return_value=discovery(instance_id=None))
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id is None


async def test_the_same_installation_twice_is_refused_even_at_another_address(
    hass: HomeAssistant, client: MagicMock
) -> None:
    make_entry().add_to_hass(hass)
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow, {"url": "https://other.example.com", "api_key": KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_the_same_address_twice_without_an_instance_id_is_refused(hass: HomeAssistant, client: MagicMock) -> None:
    make_entry(unique_id=None).add_to_hass(hass)
    client.discover = AsyncMock(return_value=discovery(instance_id=None))
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow, {"url": "HTTP://Famos.test:3000/api/public/v1", "api_key": KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_an_old_connection_without_a_unique_id_is_found_by_its_address(
    hass: HomeAssistant, client: MagicMock
) -> None:
    make_entry(unique_id=None).add_to_hass(hass)
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": KEY})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("typed", "normal"),
    [
        ("famos.test:3000", "http://famos.test:3000"),
        ("https://Family.Example.com/", "https://family.example.com"),
        ("https://x.org/family/api/public/v1/", "https://x.org/family"),
    ],
)
def test_normalize_url(typed: str, normal: str) -> None:
    assert normalize_url(typed) == normal


async def test_reauth(hass: HomeAssistant, client: MagicMock) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    client.discover = AsyncMock(side_effect=AuthenticationError("no", status=401))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "famos_old"})
    assert result["errors"] == {"base": "invalid_auth"}

    client.discover = AsyncMock(side_effect=ConnectionError("down"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "famos_new"})
    assert result["errors"] == {"base": "cannot_connect"}

    client.discover = AsyncMock(return_value=discovery())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "famos_new"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["api_key"] == "famos_new"
    assert entry.data["url"] == URL


async def test_reauth_errors_and_a_key_for_another_familyos(hass: HomeAssistant, client: MagicMock) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reauth_flow(hass)

    for error, reason in (
        (FamilyOSError("odd", status=500), "unsupported"),
        (ForbiddenError("no", status=403), "unsupported"),
        (RuntimeError("boom"), "unknown"),
    ):
        client.discover = AsyncMock(side_effect=error)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "famos_new"})
        assert result["errors"] == {"base": reason}

    client.discover = AsyncMock(return_value=discovery(instance_id="inst_other"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"api_key": "famos_other"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_family"
    assert entry.data["api_key"] == KEY


async def _reconfigure(hass: HomeAssistant, client: MagicMock) -> tuple[MockConfigEntry, str]:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    return entry, result["flow_id"]


async def test_reconfigure_changes_the_key(hass: HomeAssistant, client: MagicMock) -> None:
    entry, flow = await _reconfigure(hass, client)

    client.discover = AsyncMock(side_effect=AuthenticationError("no", status=401))
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": "famos_bad"})
    assert result["errors"] == {"base": "invalid_auth"}

    client.discover = AsyncMock(side_effect=ConnectionError("down"))
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": "famos_new"})
    assert result["errors"] == {"base": "cannot_connect"}

    client.discover = AsyncMock(side_effect=FamilyOSError("odd"))
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": "famos_new"})
    assert result["errors"] == {"base": "unsupported"}

    client.discover = AsyncMock(side_effect=RuntimeError("boom"))
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": "famos_new"})
    assert result["errors"] == {"base": "unknown"}

    client.discover = AsyncMock(return_value=discovery())
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL + "/", "api_key": " famos_new "})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {"url": URL, "api_key": "famos_new"}
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_reconfigure_to_a_new_address_for_the_same_familyos(hass: HomeAssistant, client: MagicMock) -> None:
    entry, flow = await _reconfigure(hass, client)
    result = await hass.config_entries.flow.async_configure(
        flow, {"url": "https://family.example.com", "api_key": "famos_new"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {"url": "https://family.example.com", "api_key": "famos_new"}
    assert entry.unique_id == INSTANCE


async def test_reconfigure_refuses_another_familyos(hass: HomeAssistant, client: MagicMock) -> None:
    entry, flow = await _reconfigure(hass, client)
    client.discover = AsyncMock(return_value=discovery(instance_id="inst_other"))
    result = await hass.config_entries.flow.async_configure(
        flow, {"url": "https://other.example.com", "api_key": "famos_other"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_family"
    assert entry.data == {"url": URL, "api_key": KEY}


async def test_reconfigure_without_an_instance_id_takes_the_new_address(hass: HomeAssistant, client: MagicMock) -> None:
    client.discover = AsyncMock(return_value=discovery(instance_id=None))
    entry = make_entry(unique_id=None)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flow = (await entry.start_reconfigure_flow(hass))["flow_id"]
    result = await hass.config_entries.flow.async_configure(flow, {"url": "https://moved.example.com", "api_key": "k"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["url"] == "https://moved.example.com"
    assert entry.unique_id is None


async def test_reconfigure_gives_an_old_connection_its_instance_id(hass: HomeAssistant, client: MagicMock) -> None:
    client.discover = AsyncMock(return_value=discovery(instance_id=None))
    entry = make_entry(unique_id=None)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flow = (await entry.start_reconfigure_flow(hass))["flow_id"]
    client.discover = AsyncMock(return_value=discovery())
    result = await hass.config_entries.flow.async_configure(flow, {"url": URL, "api_key": "k"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == INSTANCE


async def test_options(hass: HomeAssistant, client: MagicMock) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    client.discover = AsyncMock(side_effect=ForbiddenError("on_behalf", status=403, reason="on_behalf"))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"act_for": "member_stranger"})
    assert result["errors"] == {"act_for": "act_for_refused"}

    client.discover = AsyncMock(side_effect=RuntimeError("boom"))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"act_for": "member_leo"})
    assert result["errors"] == {"base": "unknown"}

    client.discover = AsyncMock(return_value=discovery())
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"act_for": " member_leo "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"act_for": "member_leo"}
    # Changing the options reloads the connection; the client is made again for that person.
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_options_offer_the_members_the_app_may_act_for(hass: HomeAssistant, client: MagicMock) -> None:
    client.discover = AsyncMock(return_value=discovery(acts_for=(("member_leo", "Leo"), ("member_mia", "Mia"))))
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    selector = result["data_schema"].schema["act_for"]
    assert selector.config["options"] == [
        {"value": "member_leo", "label": "Leo"},
        {"value": "member_mia", "label": "Mia"},
    ]
    assert selector.config["custom_value"] is True


async def test_options_errors(hass: HomeAssistant, client: MagicMock) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    client.discover = AsyncMock(side_effect=ConnectionError("down"))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": "cannot_connect"}
    client.discover = AsyncMock(side_effect=AuthenticationError("no", status=401))
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": "invalid_auth"}
