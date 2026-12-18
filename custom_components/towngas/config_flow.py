"""Config, options, and reauthentication flows for Towngas WeChat H5."""

from __future__ import annotations

import base64
import logging
from io import BytesIO
from typing import Any

import qrcode
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import (
    TowngasApiClient,
    TowngasApiError,
    TowngasAuthError,
    TowngasConnectionError,
    TowngasError,
    extract_bound_accounts,
    extract_organizations,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_NAME,
    CONF_AUTH_CODE,
    CONF_ORG_CODE,
    CONF_ORG_ID,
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

_LOGGER = logging.getLogger(__name__)


def _account_label(account: dict[str, str]) -> str:
    """Return a readable account selector label."""
    parts = [
        account.get("subsCode", ""),
        account.get("subsName", ""),
        account.get("subsAddr", ""),
    ]
    label = " · ".join(part for part in parts if part)
    return label or account["subsId"]


class TowngasConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle QR-code-based Towngas setup and reauthentication."""

    VERSION = 2

    @staticmethod
    def async_get_options_flow(config_entry: Any) -> OptionsFlow:
        """Return the options flow handler."""
        return TowngasOptionsFlow(config_entry)

    def __init__(self) -> None:
        self._oauth_url = ""
        self._token_state: dict[str, Any] = {}
        self._organization: dict[str, str] = {}
        self._accounts: list[dict[str, str]] = []

    def _new_api(self) -> TowngasApiClient:
        """Create a pending OAuth client that is not yet tied to an account."""
        return TowngasApiClient(
            async_get_clientsession(self.hass),
            **self._token_state,
        )

    def _api_for_account(self, account: dict[str, str]) -> TowngasApiClient:
        """Create an API client for the selected bound account."""
        return TowngasApiClient(
            async_get_clientsession(self.hass),
            **self._token_state,
            org_id=account.get("orgId") or self._organization.get("orgId", ""),
            org_code=account.get("orgCode")
            or self._organization.get("orgCode")
            or DEFAULT_ORG_CODE,
            subs_id=account["subsId"],
            subs_code=account.get("subsCode", ""),
            account_name=account.get("accountName", ""),
        )

    async def _ensure_oauth_url(self) -> bool:
        """Populate the WeChat OAuth QR URL for the current flow."""
        if self._oauth_url:
            return True
        try:
            self._oauth_url = await self._new_api().async_get_oauth_url()
        except TowngasError:
            _LOGGER.exception("Failed to obtain Towngas WeChat OAuth URL")
            return False
        return bool(self._oauth_url)

    def _oauth_placeholders(self) -> dict[str, str]:
        """Build markdown placeholders shared by all QR steps."""
        return {
            "oauth_url": self._oauth_url,
            "oauth_qr_markdown": self._oauth_qr_markdown(),
        }

    def _oauth_qr_markdown(self) -> str:
        """Render the WeChat OAuth URL as an inline PNG QR code."""
        if not self._oauth_url:
            return ""
        qr = qrcode.QRCode(border=2, box_size=5)
        qr.add_data(self._oauth_url)
        qr.make(fit=True)
        image = qr.make_image(
            fill_color="black",
            back_color="white",
        )
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"![WeChat OAuth QR](data:image/png;base64,{encoded})"

    async def _exchange_and_discover(
        self,
        auth_code: str,
    ) -> None:
        """Exchange a pasted callback code and discover bound accounts."""
        api = self._new_api()
        org_response = await api.async_get_organizations()
        organizations = extract_organizations(org_response)
        if not organizations:
            raise TowngasApiError("No Suzhou Towngas organization was returned")
        organization = next(
            (item for item in organizations if item.get("orgCode") == DEFAULT_ORG_CODE),
            organizations[0],
        )

        await api.async_exchange_auth_code(auth_code)
        self._token_state = api.token_data
        self._organization = organization

        try:
            bind_response = await api.async_query_bound_accounts(organization["orgId"])
        except TowngasAuthError:
            raise
        except TowngasError as err:
            _LOGGER.warning(
                "Unable to auto-discover Towngas bound accounts: %s",
                err,
            )
            self._accounts = []
        else:
            self._accounts = extract_bound_accounts(bind_response)
            for account in self._accounts:
                if not account.get("orgId"):
                    account["orgId"] = organization["orgId"]
                if not account.get("orgCode"):
                    account["orgCode"] = organization["orgCode"]
        finally:
            self._token_state = api.token_data

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Show the QR code, then continue to the callback-code step."""
        if user_input is not None:
            return await self.async_step_auth()
        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="user",
            description_placeholders=self._oauth_placeholders(),
            data_schema=vol.Schema({}),
        )

    async def async_step_auth(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Accept the pasted authCode from the final WeChat redirect URL."""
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
                if self._accounts:
                    return await self.async_step_select_account()
                return await self.async_step_manual_account()

        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="auth",
            description_placeholders=self._oauth_placeholders(),
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_AUTH_CODE): str,
                }
            ),
            errors=errors,
        )

    async def async_step_select_account(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Let the user select one of the automatically discovered accounts."""
        errors: dict[str, str] = {}
        accounts_by_id = {account["subsId"]: account for account in self._accounts}
        if user_input is not None:
            subs_id = user_input[CONF_SUBS_ID]
            account = accounts_by_id.get(subs_id)
            if account is None:
                errors["base"] = "invalid_account"
            else:
                result, errors = await self._async_create_entry(account)
                if result is not None:
                    return result

        return self.async_show_form(
            step_id="select_account",
            description_placeholders={
                "organisation": self._organization.get("orgName")
                or self._organization.get("shortName")
                or "苏州港华燃气",
            },
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SUBS_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=account["subsId"],
                                    label=_account_label(account),
                                )
                                for account in self._accounts
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_manual_account(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Accept subsId/subsCode manually if account discovery is unavailable."""
        errors: dict[str, str] = {}
        if user_input is not None:
            account = {
                "subsId": user_input[CONF_SUBS_ID].strip(),
                "subsCode": user_input[CONF_SUBS_CODE].strip(),
                "accountName": user_input.get(CONF_ACCOUNT_NAME, "").strip(),
                "orgId": self._organization["orgId"],
                "orgCode": self._organization.get("orgCode") or DEFAULT_ORG_CODE,
            }
            if not account["subsId"] or not account["subsCode"]:
                errors["base"] = "invalid_account"
            else:
                result, errors = await self._async_create_entry(account)
                if result is not None:
                    return result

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

    async def _async_create_entry(
        self,
        account: dict[str, str],
    ) -> tuple[config_entries.ConfigFlowResult | None, dict[str, str]]:
        """Validate an account and create a config entry."""
        api = self._api_for_account(account)
        try:
            await api.async_validate()
        except TowngasAuthError:
            return None, {"base": "invalid_auth"}
        except TowngasConnectionError:
            return None, {"base": "cannot_connect"}
        except TowngasApiError as err:
            _LOGGER.debug("Towngas account validation failed: %s", err)
            return None, {"base": "invalid_account"}

        org_code = api.org_code
        subs_code = api.subs_code
        unique_id = f"{org_code}_{subs_code}"
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()
        alias = account.get("accountName") or api.account_name
        return (
            self.async_create_entry(
                title=f"{NAME} {alias or subs_code}",
                data={
                    CONF_ACCESS_TOKEN: api.access_token,
                    CONF_REFRESH_TOKEN: api.refresh_token,
                    CONF_TOKEN_CREATE_TIME: api.token_create_time,
                    CONF_TOKEN_EXPIRES_IN: api.token_expires_in,
                    CONF_ORG_ID: api.org_id,
                    CONF_ORG_CODE: org_code,
                    CONF_SUBS_ID: api.subs_id,
                    CONF_SUBS_CODE: subs_code,
                    CONF_ACCOUNT_NAME: alias,
                },
                options={
                    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL_SECONDS,
                    CONF_TOKEN_REFRESH_INTERVAL: (DEFAULT_TOKEN_REFRESH_INTERVAL),
                },
            ),
            {},
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication after the refresh token is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Show a fresh QR code for reauthentication."""
        if user_input is not None:
            return await self.async_step_reauth_token()
        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="reauth_confirm",
            description_placeholders=self._oauth_placeholders(),
            data_schema=vol.Schema({}),
        )

    async def async_step_reauth_token(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Exchange a new authCode and prefer the existing bound account."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            try:
                await self._exchange_and_discover(user_input[CONF_AUTH_CODE])
            except TowngasAuthError:
                errors["base"] = "invalid_auth"
            except TowngasConnectionError:
                errors["base"] = "cannot_connect"
            except TowngasApiError as err:
                _LOGGER.debug("Towngas reauth discovery failed: %s", err)
                errors["base"] = "api_error"
            else:
                existing_subs_id = entry.data.get(CONF_SUBS_ID)
                existing_subs_code = entry.data.get(CONF_SUBS_CODE)
                matched = next(
                    (
                        account
                        for account in self._accounts
                        if (existing_subs_id and account["subsId"] == existing_subs_id)
                        or (
                            existing_subs_code
                            and account.get("subsCode") == existing_subs_code
                        )
                    ),
                    None,
                )
                if matched is not None:
                    result, errors = await self._async_finish_reauth(matched)
                    if result is not None:
                        return result
                else:
                    return await self.async_step_reauth_manual()

        if not await self._ensure_oauth_url():
            return self.async_abort(reason="oauth_url_failed")
        return self.async_show_form(
            step_id="reauth_token",
            description_placeholders=self._oauth_placeholders(),
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_AUTH_CODE): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth_manual(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Confirm account IDs when reauth discovery cannot match the entry."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            account = {
                "subsId": user_input[CONF_SUBS_ID].strip(),
                "subsCode": user_input[CONF_SUBS_CODE].strip(),
                "accountName": entry.data.get(CONF_ACCOUNT_NAME, ""),
                "orgId": self._organization["orgId"],
                "orgCode": self._organization.get("orgCode") or DEFAULT_ORG_CODE,
            }
            if not account["subsId"] or not account["subsCode"]:
                errors["base"] = "invalid_account"
            else:
                result, errors = await self._async_finish_reauth(account)
                if result is not None:
                    return result

        return self.async_show_form(
            step_id="reauth_manual",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SUBS_ID,
                        default=entry.data.get(CONF_SUBS_ID, ""),
                    ): str,
                    vol.Required(
                        CONF_SUBS_CODE,
                        default=entry.data.get(CONF_SUBS_CODE, ""),
                    ): str,
                }
            ),
            errors=errors,
        )

    async def _async_finish_reauth(
        self,
        account: dict[str, str],
    ) -> tuple[config_entries.ConfigFlowResult | None, dict[str, str]]:
        """Validate refreshed authorization and update the existing entry."""
        entry = self._get_reauth_entry()
        account = {
            **account,
            "accountName": entry.data.get(CONF_ACCOUNT_NAME, ""),
        }
        api = self._api_for_account(account)
        try:
            await api.async_validate()
        except TowngasAuthError:
            return None, {"base": "invalid_auth"}
        except TowngasConnectionError:
            return None, {"base": "cannot_connect"}
        except TowngasApiError:
            return None, {"base": "invalid_account"}

        new_data = {
            **entry.data,
            **api.token_data,
            CONF_ORG_ID: api.org_id,
            CONF_ORG_CODE: api.org_code,
            CONF_SUBS_ID: api.subs_id,
            CONF_SUBS_CODE: api.subs_code,
        }
        return (
            self.async_update_reload_and_abort(entry, data=new_data),
            {},
        )


class TowngasOptionsFlow(OptionsFlow):
    """Allow changing data and token keepalive intervals."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Show integration options."""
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

        scan_interval = self._entry.options.get(
            CONF_SCAN_INTERVAL,
            DEFAULT_SCAN_INTERVAL_SECONDS,
        )
        token_refresh_interval = self._entry.options.get(
            CONF_TOKEN_REFRESH_INTERVAL,
            DEFAULT_TOKEN_REFRESH_INTERVAL,
        )
        return self.async_show_form(
            step_id="init",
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
