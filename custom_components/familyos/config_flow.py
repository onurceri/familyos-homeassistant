"""Add FamilyOS: its address and an app key, checked by asking FamilyOS who we are."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import probatio as vol
from familyos import AuthenticationError, Discovery, FamilyOS, FamilyOSError, ForbiddenError
from familyos import ConnectionError as FamilyOSConnectionError
from familyos import TimeoutError as FamilyOSTimeoutError
from homeassistant.config_entries import ConfigEntryState, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.typing import UNDEFINED, UndefinedType

from .const import CONF_ACT_FOR, DOMAIN, LOGGER
from .coordinator import FamilyOSConfigEntry

_API_PATH = "/api/public/v1"
_EXAMPLES = {"local_example": "http://192.168.1.20:3000", "remote_example": "https://family.example.com"}
_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))
_URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))


def normalize_url(value: str) -> str:
    """The address as one stable text: scheme and host in lower case, no trailing slash, no API path."""
    text = value.strip()
    if "://" not in text:
        text = "http://" + text
    parts = urlsplit(text)
    path = parts.path.rstrip("/").removesuffix(_API_PATH).rstrip("/")
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{path}"


class CannotConnect(Exception):
    """FamilyOS did not answer."""


class InvalidAuth(Exception):
    """FamilyOS refused the key."""


class Unsupported(Exception):
    """The address is not a FamilyOS with the public API."""


async def _discover(hass: Any, url: str, key: str, on_behalf_of: str | None = None) -> Discovery:
    client = FamilyOS(url, key, session=async_get_clientsession(hass), on_behalf_of=on_behalf_of)
    try:
        found = await client.discover()
    except AuthenticationError as err:
        raise InvalidAuth from err
    except (FamilyOSConnectionError, FamilyOSTimeoutError) as err:
        raise CannotConnect from err
    except ForbiddenError:
        raise
    except FamilyOSError as err:
        LOGGER.debug("FamilyOS at %s answered unexpectedly: %s", url, err)
        raise Unsupported from err
    if found.api != "v1":
        raise Unsupported
    return found


class FamilyOSConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the address and the key."""

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The address and the key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            key = user_input[CONF_API_KEY].strip()
            try:
                found = await _discover(self.hass, url, key)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Unsupported, ForbiddenError:
                errors["base"] = "unsupported"
            except Exception:
                LOGGER.exception("Unexpected error while checking FamilyOS")
                errors["base"] = "unknown"
            else:
                # A connection made before FamilyOS named its installation has no unique ID, so the address is
                # checked too.
                self._async_abort_entries_match({CONF_URL: url})
                if found.instance_id:
                    await self.async_set_unique_id(found.instance_id)
                    self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"FamilyOS ({urlsplit(url).netloc})",
                    data={CONF_URL: url, CONF_API_KEY: key},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=(user_input or {}).get(CONF_URL, "")): _URL_SELECTOR,
                    vol.Required(CONF_API_KEY): _KEY_SELECTOR,
                }
            ),
            errors=errors,
            description_placeholders=_EXAMPLES,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The key was refused: ask for a new one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new key for the same FamilyOS."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input[CONF_API_KEY].strip()
            try:
                found = await _discover(self.hass, entry.data[CONF_URL], key)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Unsupported, ForbiddenError:
                errors["base"] = "unsupported"
            except Exception:
                LOGGER.exception("Unexpected error while checking FamilyOS")
                errors["base"] = "unknown"
            else:
                await self._async_abort_if_other_instance(entry, found)
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: key}, unique_id=_adopt_instance(entry, found)
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _KEY_SELECTOR}),
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A new key (and the address, if it moved), without waiting for the old key to be refused."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            key = user_input[CONF_API_KEY].strip()
            try:
                found = await _discover(self.hass, url, key)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Unsupported, ForbiddenError:
                errors["base"] = "unsupported"
            except Exception:
                LOGGER.exception("Unexpected error while checking FamilyOS")
                errors["base"] = "unknown"
            else:
                # A key for another FamilyOS must not take over this connection's entities; a new address for the
                # same one is fine.
                await self._async_abort_if_other_instance(entry, found)
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_URL: url, CONF_API_KEY: key}, unique_id=_adopt_instance(entry, found)
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL, default=(user_input or entry.data)[CONF_URL]): _URL_SELECTOR,
                    vol.Required(CONF_API_KEY): _KEY_SELECTOR,
                }
            ),
            errors=errors,
            description_placeholders={"url": entry.data[CONF_URL], **_EXAMPLES},
        )

    async def _async_abort_if_other_instance(self, entry: FamilyOSConfigEntry, found: Discovery) -> None:
        """Stop when the key is for another FamilyOS than the one this connection is for."""
        if found.instance_id and entry.unique_id is not None:
            await self.async_set_unique_id(found.instance_id)
            self._abort_if_unique_id_mismatch(reason="wrong_family")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: FamilyOSConfigEntry) -> OptionsFlowWithReload:
        """The option: whom to act for."""
        return FamilyOSOptionsFlow()


def _adopt_instance(entry: FamilyOSConfigEntry, found: Discovery) -> str | UndefinedType:
    """The unique ID to give a connection that has none yet (it was made before FamilyOS named its installation)."""
    if entry.unique_id is None and found.instance_id:
        return found.instance_id
    return UNDEFINED


class FamilyOSOptionsFlow(OptionsFlowWithReload):
    """The member to act for."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show and check the options."""
        errors: dict[str, str] = {}
        entry = self.config_entry
        if user_input is not None:
            member = (user_input.get(CONF_ACT_FOR) or "").strip()
            try:
                # FamilyOS refuses a person the app may not act for; better to hear it now than at every poll.
                await _discover(self.hass, entry.data[CONF_URL], entry.data[CONF_API_KEY], member or None)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except ForbiddenError, Unsupported:
                errors[CONF_ACT_FOR] = "act_for_refused"
            except Exception:
                LOGGER.exception("Unexpected error while checking FamilyOS")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(data={CONF_ACT_FOR: member})
        current = user_input or entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_ACT_FOR, description={"suggested_value": current.get(CONF_ACT_FOR, "")}
                    ): self._selector()
                }
            ),
            errors=errors,
        )

    def _selector(self) -> SelectSelector | TextSelector:
        """The members the app may act for when FamilyOS tells (0.4 or newer), else a field for their id."""
        entry = self.config_entry
        acts_for = entry.runtime_data.data.discovery.acts_for if entry.state is ConfigEntryState.LOADED else []
        if not acts_for:
            return TextSelector()
        return SelectSelector(
            SelectSelectorConfig(
                options=[SelectOptionDict(value=who.member_id, label=who.name) for who in acts_for],
                mode=SelectSelectorMode.DROPDOWN,
                custom_value=True,
            )
        )
