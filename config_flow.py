"""Config, options, and reauthentication flows for Towngas WeChat H5."""

from __future__ import annotations

import base64
from io import BytesIO
import logging
from typing import Any

import qrcode
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    TowngasApiClient,
    TowngasApiError,
    TowngasAuthError,
    TowngasConnectionError,
    TowngasError,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_NAME,
    CONF_ACCOUNTS,
    CONF_AUTH_CODE,
    CONF_CLIENT_ID,
    CONF_ORG_CODE,
    CONF_ORG_ID,
    CONF_OVERWRITE_NAMES,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_SUBS_CODE,
    CONF_SUBS_ID,
    CONF_TOKEN_CREATE_TIME,
    CONF_TOKEN_EXPIRES_IN,
    CONF_TOKEN_REFRESH_INTERVAL,
    DEFAULT_ORG_CODE,
    DEFAULT_SCAN_INTERVAL_SECONDS,
    DEFAULT_TOKEN_REFRESH_INTERVAL,
    DOMAIN,
    MAX_TOKEN_REFRESH_INTERVAL,
    MIN_TOKEN_REFRESH_INTERVAL,
    NAME,
)
from .model import TowngasAccountConfig, build_entry_title
from .orgs import (
    TOWNGAS_ORGS,
    build_wechat_client_id,
    get_org_name,
    normalize_org_code,
)

_LOGGER = logging.getLogger(__name__)

_ORG_SELECT_OPTIONS: list[SelectOptionDict] = [
    SelectOptionDict(
        value=org.org_code,
        label=f"{org.org_name} ({org.org_code})",
    )
    for org in TOWNGAS_ORGS
]


def _org_selector() -> SelectSelector:
    """Return a searchable dropdown selector for Towngas branch companies."""
    return SelectSelector(
        SelectSelectorConfig(
            options=_ORG_SELECT_OPTIONS,
            mode=SelectSelectorMode.DROPDOWN,
            custom_value=True,
            sort=True,
        )
    )


def _configured_account_keys(
    hass: HomeAssistant,
    exclude_entry_id: str | None = None,
) -> set[str]:
    """Return all configured org_code_subs_code keys across existing entries."""
    keys: set[str] = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        if exclude_entry_id and entry.entry_id == exclude_entry_id:
            continue
        if CONF_ACCOUNTS in entry.data:
            for item in entry.data[CONF_ACCOUNTS]:
                keys.add(TowngasAccountConfig.from_mapping(item).key)
        elif CONF_ORG_CODE in entry.data and CONF_SUBS_CODE in entry.data:
            keys.add(
                f"{normalize_org_code(str(entry.data[CONF_ORG_CODE]))}_"
                f"{str(entry.data[CONF_SUBS_CODE]).strip()}"
            )
    return keys


def _entry_accounts(
    entry: config_entries.ConfigEntry,
) -> list[TowngasAccountConfig]:
    """Read accounts list from a config entry."""
    return [
        TowngasAccountConfig.from_mapping(item)
        for item in entry.data.get(CONF_ACCOUNTS, [])
        if isinstance(item, dict)
    ]


def _render_qr_markdown(url: str) -> str:
    """Render an OAuth URL as an inline PNG QR code for HA Markdown."""
    if not url:
        return ""
    qr = qrcode.QRCode(border=2, box_size=5)
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"![WeChat OAuth QR](data:image/png;base64,{encoded})"


class TowngasConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle multi-region QR-code Towngas setup and reauthentication."""

    VERSION = 3

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> OptionsFlow:
        """Return the options flow handler."""
        return TowngasOptionsFlow()

    def __init__(self) -> None:
        self._org_code: str = DEFAULT_ORG_CODE
        self._client_id: str = build_wechat_client_id(DEFAULT_ORG_CODE)
        self._oauth_url: str = ""
        self._token_state: dict[str, Any] = {}
        self._organization: dict[str, str] = {}
        self._accounts: list[TowngasAccountConfig] = []

    def _new_api(self) -> TowngasApiClient:
        return TowngasApiClient(
            async_get_clientsession(self.hass),
            client_id=self._client_id,
            org_code=self._org_code,
            **self._token_state,
        )

    async def _ensure_oauth_url(self) -> bool:
        if self._oauth_url:
            return True
        try:
            self._oauth_url = await self._new_api().async_get_oauth_url()
        except TowngasError:
            _LOGGER.exception(
                "Failed to obtain Towngas WeChat OAuth URL for clientid=%s",
                self._client_id,
            )
            return False
        return bool(self._oauth_url)

    def _oauth_placeholders(self) -> dict[str, str]:
        return {
            "company": get_org_name(self._org_code),
            "client_id": self._client_id,
            "oauth_url": self._oauth_url,
            "oauth_qr_markdown": _render_qr_markdown(self._oauth_url),
        }

    async def _exchange_and_discover(self, auth_code: str) -> None:
        api = self._new_api()
        await api.async_exchange_auth_code(auth_code)
        self._token_state = api.token_data
        organization, accounts, _ = await api.async_discover_accounts(self._org_code)
        self._organization = organization
        self._accounts = accounts
        self._token_state = api.token_data

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Step 1: select gas company (auto-deriving WeChat H5 clientid)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            org_code = normalize_org_code(user_input[CONF_ORG_CODE])
            custom_client_id = user_input.get(CONF_CLIENT_ID, "").strip()
            if not org_code and not custom_client_id:
                errors[CONF_ORG_CODE] = "invalid_account"
            else:
                self._org_code = org_code or DEFAULT_ORG_CODE
                self._client_id = custom_client_id or build_wechat_client_id(
                    self._org_code
                )
                self._oauth_url = ""
                if not await self._ensure_oauth_url():
                    errors["base"] = "oauth_url_failed"
                else:
                    return await self.async_step_auth()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ORG_CODE,
                        default=self._org_code,
                    ): _org_selector(),
                    vol.Optional(CONF_CLIENT_ID, default=""): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.TEXT)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_auth(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Step 2: scan WeChat QR code, paste authCode, and auto-import all accounts."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await self._exchange_and_discover(user_input[CONF_AUTH_CODE])
            except TowngasAuthError:
                errors["base"] = "invalid_auth"
            except TowngasConnectionError:
                errors["base"] = "cannot_connect"
            except TowngasApiError as err:
                _LOGGER.debug("Towngas auth/discovery failed: %s", err)
                errors["base"] = "api_error"
            else:
                if not self._accounts:
                    return await self.async_step_manual_account()

                existing_keys = _configured_account_keys(self.hass)
                new_accounts = [
                    acc for acc in self._accounts if acc.key not in existing_keys
                ]
                if not new_accounts:
                    return self.async_abort(reason="already_configured")

                api = self._new_api()
                try:
                    await api.async_validate_account(new_accounts[0])
                except TowngasAuthError:
                    errors["base"] = "invalid_auth"
                except TowngasConnectionError:
                    errors["base"] = "cannot_connect"
                except TowngasApiError as err:
                    _LOGGER.debug("Towngas account validation failed: %s", err)
                    errors["base"] = "invalid_account"
                else:
                    self._token_state = api.token_data
                    await self.async_set_unique_id(new_accounts[0].key)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=build_entry_title(new_accounts, NAME),
                        data={
                            CONF_ORG_CODE: self._org_code,
                            CONF_CLIENT_ID: self._client_id,
                            **self._token_state,
                            CONF_ACCOUNTS: [acc.as_dict() for acc in new_accounts],
                        },
                        options={
                            CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL_SECONDS,
                            CONF_TOKEN_REFRESH_INTERVAL: DEFAULT_TOKEN_REFRESH_INTERVAL,
                        },
                    )

        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="auth",
            description_placeholders=self._oauth_placeholders(),
            data_schema=vol.Schema({vol.Required(CONF_AUTH_CODE): str}),
            errors=errors,
        )

    async def async_step_manual_account(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Fallback step if queryBindList returned no accounts."""
        errors: dict[str, str] = {}
        if user_input is not None:
            account = TowngasAccountConfig(
                org_id=self._organization.get("orgId", ""),
                org_code=self._organization.get("orgCode") or self._org_code,
                subs_id=user_input[CONF_SUBS_ID].strip(),
                subs_code=user_input[CONF_SUBS_CODE].strip(),
                account_name=user_input.get(CONF_ACCOUNT_NAME, "").strip(),
            )
            if not account.org_id or not account.subs_id or not account.subs_code:
                errors["base"] = "invalid_account"
            else:
                api = self._new_api()
                try:
                    await api.async_validate_account(account)
                except TowngasAuthError:
                    errors["base"] = "invalid_auth"
                except TowngasConnectionError:
                    errors["base"] = "cannot_connect"
                except TowngasApiError:
                    errors["base"] = "invalid_account"
                else:
                    await self.async_set_unique_id(account.key)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=build_entry_title([account], NAME),
                        data={
                            CONF_ORG_CODE: self._org_code,
                            CONF_CLIENT_ID: self._client_id,
                            **api.token_data,
                            CONF_ACCOUNTS: [account.as_dict()],
                        },
                        options={
                            CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL_SECONDS,
                            CONF_TOKEN_REFRESH_INTERVAL: DEFAULT_TOKEN_REFRESH_INTERVAL,
                        },
                    )

        return self.async_show_form(
            step_id="manual_account",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SUBS_ID): str,
                    vol.Required(CONF_SUBS_CODE): str,
                    vol.Optional(CONF_ACCOUNT_NAME, default=""): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication after the refresh token is rejected."""
        entry = self._get_reauth_entry()
        accounts = _entry_accounts(entry)
        self._org_code = normalize_org_code(
            str(
                entry.data.get(CONF_ORG_CODE)
                or (accounts[0].org_code if accounts else DEFAULT_ORG_CODE)
            )
        )
        self._client_id = str(
            entry.data.get(CONF_CLIENT_ID, "")
        ).strip() or build_wechat_client_id(self._org_code)
        self._oauth_url = ""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Show QR code and accept pasted authCode to refresh all linked accounts."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        existing_accounts = _entry_accounts(entry)

        if user_input is not None:
            try:
                await self._exchange_and_discover(user_input[CONF_AUTH_CODE])
            except TowngasAuthError:
                errors["base"] = "invalid_auth"
            except TowngasConnectionError:
                errors["base"] = "cannot_connect"
            except TowngasApiError as err:
                _LOGGER.debug("Towngas reauth failed: %s", err)
                errors["base"] = "api_error"
            else:
                discovered_by_key = {acc.key: acc for acc in self._accounts}
                merged_accounts: list[TowngasAccountConfig] = []
                seen_keys: set[str] = set()

                for old in existing_accounts:
                    remote = discovered_by_key.get(old.key)
                    if remote is not None:
                        merged_accounts.append(
                            TowngasAccountConfig(
                                org_id=remote.org_id,
                                org_code=remote.org_code,
                                subs_id=remote.subs_id,
                                subs_code=remote.subs_code,
                                account_name=old.account_name or remote.account_name,
                            )
                        )
                    elif old.org_id and old.subs_id:
                        merged_accounts.append(old)
                    seen_keys.add(old.key)

                # If migrated from v1 (no valid subs_id yet), adopt all discovered accounts.
                if not merged_accounts:
                    merged_accounts = list(self._accounts)

                if not merged_accounts:
                    errors["base"] = "invalid_account"
                else:
                    api = self._new_api()
                    try:
                        await api.async_validate_account(merged_accounts[0])
                    except TowngasAuthError:
                        errors["base"] = "invalid_auth"
                    except TowngasConnectionError:
                        errors["base"] = "cannot_connect"
                    except TowngasApiError:
                        errors["base"] = "invalid_account"
                    else:
                        new_data = {
                            **entry.data,
                            CONF_ORG_CODE: self._org_code,
                            CONF_CLIENT_ID: self._client_id,
                            **api.token_data,
                            CONF_ACCOUNTS: [
                                acc.as_dict() for acc in merged_accounts
                            ],
                        }
                        return self.async_update_reload_and_abort(
                            entry,
                            title=build_entry_title(merged_accounts, NAME),
                            data=new_data,
                        )

        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders={
                **self._oauth_placeholders(),
                "name": entry.title,
            },
            data_schema=vol.Schema({vol.Required(CONF_AUTH_CODE): str}),
            errors=errors,
        )


class TowngasOptionsFlow(OptionsFlow):
    """Manage linked gas accounts and polling/keepalive intervals."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Show management menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "sync_accounts",
                "edit_account",
                "remove_account",
                "intervals",
            ],
        )

    def _get_client(self) -> TowngasApiClient:
        if (
            self.config_entry.state is ConfigEntryState.LOADED
            and getattr(self.config_entry, "runtime_data", None) is not None
        ):
            return self.config_entry.runtime_data.client
        org_code = normalize_org_code(
            str(self.config_entry.data.get(CONF_ORG_CODE, DEFAULT_ORG_CODE))
        )
        return TowngasApiClient(
            async_get_clientsession(self.hass),
            client_id=str(
                self.config_entry.data.get(CONF_CLIENT_ID, "")
            ).strip()
            or build_wechat_client_id(org_code),
            org_code=org_code,
            access_token=str(self.config_entry.data.get(CONF_ACCESS_TOKEN, "")),
            refresh_token=str(self.config_entry.data.get(CONF_REFRESH_TOKEN, "")),
            token_create_time=self.config_entry.data.get(
                CONF_TOKEN_CREATE_TIME, 0
            ),
            token_expires_in=self.config_entry.data.get(
                CONF_TOKEN_EXPIRES_IN, 7200
            ),
        )

    async def async_step_sync_accounts(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Sync bound gas accounts from WeChat H5 automatically."""
        errors: dict[str, str] = {}
        current_accounts = _entry_accounts(self.config_entry)
        org_code = normalize_org_code(
            str(
                self.config_entry.data.get(CONF_ORG_CODE)
                or (
                    current_accounts[0].org_code
                    if current_accounts
                    else DEFAULT_ORG_CODE
                )
            )
        )

        if user_input is not None:
            overwrite_names = bool(user_input.get(CONF_OVERWRITE_NAMES, False))
            client = self._get_client()
            try:
                _, discovered, _ = await client.async_discover_accounts(org_code)
            except TowngasAuthError:
                errors["base"] = "invalid_auth"
            except TowngasConnectionError:
                errors["base"] = "cannot_connect"
            except TowngasApiError:
                errors["base"] = "api_error"
            else:
                if not discovered:
                    errors["base"] = "no_bind_accounts"
                else:
                    other_entry_keys = _configured_account_keys(
                        self.hass,
                        exclude_entry_id=self.config_entry.entry_id,
                    )
                    discovered_by_key = {acc.key: acc for acc in discovered}

                    updated_accounts: list[TowngasAccountConfig] = []
                    kept_keys: set[str] = set()
                    for acc in current_accounts:
                        remote = discovered_by_key.get(acc.key)
                        if remote is not None:
                            updated_accounts.append(
                                TowngasAccountConfig(
                                    org_id=remote.org_id,
                                    org_code=remote.org_code,
                                    subs_id=remote.subs_id,
                                    subs_code=remote.subs_code,
                                    account_name=(
                                        remote.account_name
                                        if overwrite_names or not acc.account_name
                                        else acc.account_name
                                    ),
                                )
                            )
                        else:
                            updated_accounts.append(acc)
                        kept_keys.add(acc.key)

                    for acc in discovered:
                        if acc.key not in kept_keys and acc.key not in other_entry_keys:
                            updated_accounts.append(acc)
                            kept_keys.add(acc.key)

                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        title=build_entry_title(updated_accounts, NAME),
                        data={
                            **self.config_entry.data,
                            **client.token_data,
                            CONF_ACCOUNTS: [
                                acc.as_dict() for acc in updated_accounts
                            ],
                        },
                    )
                    await self.hass.config_entries.async_reload(
                        self.config_entry.entry_id
                    )
                    return self.async_create_entry(
                        title="", data=dict(self.config_entry.options)
                    )

        return self.async_show_form(
            step_id="sync_accounts",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_OVERWRITE_NAMES,
                        default=False,
                    ): BooleanSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_edit_account(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Rename a linked gas account."""
        current_accounts = _entry_accounts(self.config_entry)
        if user_input is not None:
            target_key = user_input[CONF_SUBS_CODE]
            new_name = user_input.get(CONF_ACCOUNT_NAME, "").strip()
            updated_accounts = [
                TowngasAccountConfig(
                    org_id=acc.org_id,
                    org_code=acc.org_code,
                    subs_id=acc.subs_id,
                    subs_code=acc.subs_code,
                    account_name=(
                        new_name if acc.key == target_key else acc.account_name
                    ),
                )
                for acc in current_accounts
            ]
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                title=build_entry_title(updated_accounts, NAME),
                data={
                    **self.config_entry.data,
                    CONF_ACCOUNTS: [acc.as_dict() for acc in updated_accounts],
                },
            )
            await self.hass.config_entries.async_reload(self.config_entry.entry_id)
            return self.async_create_entry(
                title="", data=dict(self.config_entry.options)
            )

        options = [
            SelectOptionDict(
                value=acc.key,
                label=f"{acc.display_name} ({acc.org_name} / {acc.subs_code})",
            )
            for acc in current_accounts
        ]
        return self.async_show_form(
            step_id="edit_account",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SUBS_CODE): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional(CONF_ACCOUNT_NAME, default=""): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.TEXT)
                    ),
                }
            ),
        )

    async def async_step_remove_account(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Remove a linked gas account and clean up its device."""
        current_accounts = _entry_accounts(self.config_entry)
        if len(current_accounts) <= 1:
            return self.async_abort(reason="cannot_remove_last_account")

        if user_input is not None:
            target_key = user_input[CONF_SUBS_CODE]
            updated_accounts = [
                acc for acc in current_accounts if acc.key != target_key
            ]
            device_registry = dr.async_get(self.hass)
            device = device_registry.async_get_device(
                identifiers={(DOMAIN, target_key)}
            )
            if device is not None:
                device_registry.async_update_device(
                    device.id,
                    remove_config_entry_id=self.config_entry.entry_id,
                )

            self.hass.config_entries.async_update_entry(
                self.config_entry,
                title=build_entry_title(updated_accounts, NAME),
                data={
                    **self.config_entry.data,
                    CONF_ACCOUNTS: [acc.as_dict() for acc in updated_accounts],
                },
            )
            await self.hass.config_entries.async_reload(self.config_entry.entry_id)
            return self.async_create_entry(
                title="", data=dict(self.config_entry.options)
            )

        options = [
            SelectOptionDict(
                value=acc.key,
                label=f"{acc.display_name} ({acc.org_name} / {acc.subs_code})",
            )
            for acc in current_accounts
        ]
        return self.async_show_form(
            step_id="remove_account",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SUBS_CODE): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
        )

    async def async_step_intervals(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Adjust data polling and token keepalive intervals."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_TOKEN_REFRESH_INTERVAL: user_input[
                        CONF_TOKEN_REFRESH_INTERVAL
                    ],
                },
            )

        scan_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            DEFAULT_SCAN_INTERVAL_SECONDS,
        )
        token_refresh_interval = self.config_entry.options.get(
            CONF_TOKEN_REFRESH_INTERVAL,
            DEFAULT_TOKEN_REFRESH_INTERVAL,
        )
        return self.async_show_form(
            step_id="intervals",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=scan_interval,
                    ): vol.All(int, vol.Range(min=60, max=86400)),
                    vol.Optional(
                        CONF_TOKEN_REFRESH_INTERVAL,
                        default=token_refresh_interval,
                    ): vol.All(
                        int,
                        vol.Range(
                            min=MIN_TOKEN_REFRESH_INTERVAL,
                            max=MAX_TOKEN_REFRESH_INTERVAL,
                        ),
                    ),
                }
            ),
        )
