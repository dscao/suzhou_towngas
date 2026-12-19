"""Async client for the Towngas WeChat H5 portal (multi-region & multi-account)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import aiohttp

from .const import (
    API_PATH,
    AUTH_ERROR_CODES,
    BASE_URL,
    BILL_CACHE_LIMIT,
    DAILY_USAGE_CACHE_LIMIT,
    DAILY_USAGE_LOOKBACK_DAYS,
    DAILY_USAGE_REFRESH_INTERVAL,
    DEFAULT_HISTORY_LIMIT,
    DEFAULT_ORG_CODE,
    DEFAULT_WECHAT_CLIENT_ID,
    HISTORY_PAGE_SIZE,
    OAUTH_PATH,
    SIGN_SALT,
    USER_AGENT,
)
from .model import (
    TowngasAccountConfig,
    TowngasSnapshot,
    merge_bill_history,
    merge_daily_usage,
    normalize_daily_usage_rows,
    normalize_h5_snapshot,
)
from .orgs import build_wechat_client_id, normalize_org_code

_LOGGER = logging.getLogger(__name__)


class TowngasError(Exception):
    """Base error for the Towngas integration."""


class TowngasConnectionError(TowngasError):
    """Raised when the portal cannot be reached."""


class TowngasAuthError(TowngasError):
    """Raised when user authorization is missing, invalid, or expired."""


class TowngasApiError(TowngasError):
    """Raised when the portal returns an application error."""


TokenUpdateCallback = Callable[[str, str, float, int], Awaitable[None]]
AccountBillUpdateCallback = Callable[
    [str, tuple[dict[str, Any], ...]],
    Awaitable[None],
]
AccountDailyUsageUpdateCallback = Callable[
    [str, tuple[dict[str, Any], ...]],
    Awaitable[None],
]

_CST = timezone(timedelta(hours=8))


def build_signature(params: Mapping[str, Any]) -> str:
    """Return the VCC request signature used by the H5 frontend."""
    raw = "".join(
        f"{key}{params[key]}"
        for key in sorted(params)
        if key != "sign" and params[key] is not None and params[key] != ""
    )
    return hashlib.md5(f"{raw}{SIGN_SALT}".encode()).hexdigest().upper()


def extract_auth_code(value: str) -> str:
    """Extract a VCC authCode from a callback URL or raw pasted value."""
    text = value.strip()
    if not text:
        return ""

    candidates = [text]
    if "://" in text:
        parsed = urlsplit(text)
        candidates = [parsed.query, parsed.fragment.lstrip("?"), text]
    for candidate in candidates:
        query = parse_qs(candidate, keep_blank_values=True)
        for key in ("authCode", "code"):
            values = query.get(key)
            if values and values[0].strip():
                return unquote(values[0]).strip()

    for key in ("authCode=", "code="):
        if key in text:
            val = text.split(key, 1)[1]
            return unquote(val.split("&", 1)[0].split("#", 1)[0]).strip()
    return unquote(text)


def _iter_mappings(value: Any) -> Iterator[Mapping[str, Any]]:
    """Yield all dictionaries nested under a portal response."""
    if isinstance(value, Mapping):
        yield value
        for item in value.values():
            yield from _iter_mappings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_mappings(item)


def _first_value(data: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return None


def _error_message(data: Mapping[str, Any], default: str) -> str:
    """Return a safe portal error message that includes its result code."""
    message = (
        data.get("resultMsg")
        or data.get("message")
        or data.get("error_description")
        or data.get("error")
        or default
    )
    code = str(data.get("resultCode") or "").strip()
    if code and code not in str(message):
        return f"{message} ({code})"
    return str(message)


def extract_organizations(response: Mapping[str, Any]) -> list[dict[str, str]]:
    """Return organizations from an /org/orgList response."""
    organizations: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in _iter_mappings(response.get("datas")):
        org_id = _first_value(item, "orgId", "org_id")
        if not org_id:
            continue
        org_id_text = str(org_id).strip()
        if org_id_text in seen:
            continue
        seen.add(org_id_text)
        raw_org_code = str(
            _first_value(item, "orgCode", "org_code") or DEFAULT_ORG_CODE
        )
        organizations.append(
            {
                "orgId": org_id_text,
                "orgCode": normalize_org_code(raw_org_code),
                "orgName": str(
                    _first_value(item, "orgName", "shortName", "org_name") or ""
                ).strip(),
                "shortName": str(
                    _first_value(item, "shortName", "orgShortName") or ""
                ).strip(),
            }
        )
    return organizations


def extract_bound_accounts(
    response: Mapping[str, Any],
    *,
    default_org_id: str = "",
    default_org_code: str = DEFAULT_ORG_CODE,
) -> list[TowngasAccountConfig]:
    """Return bound gas accounts from a queryBindList response."""
    default_accounts: list[TowngasAccountConfig] = []
    other_accounts: list[TowngasAccountConfig] = []
    seen_ids: set[str] = set()

    for item in _iter_mappings(response.get("datas")):
        subs_id = _first_value(item, "subsId", "subsID", "subs_id")
        if not subs_id:
            continue
        subs_id_text = str(subs_id).strip()
        if subs_id_text in seen_ids:
            continue
        subs_code = _first_value(item, "subsCode", "subs_code", "accountNo")
        if not subs_code:
            continue
        seen_ids.add(subs_id_text)

        subs_addr = str(
            _first_value(
                item,
                "displayAddr",
                "displayAddress",
                "subsAddr",
                "subsAddress",
                "desplayAddr",
                "address",
            )
            or ""
        ).strip()
        nick_name = str(
            _first_value(item, "nickName", "subsName", "subs_name", "name") or ""
        ).strip()
        org_id = str(_first_value(item, "orgId", "org_id") or default_org_id).strip()
        org_code = normalize_org_code(
            str(_first_value(item, "orgCode", "org_code") or default_org_code)
        )

        account = TowngasAccountConfig(
            org_id=org_id,
            org_code=org_code,
            subs_id=subs_id_text,
            subs_code=str(subs_code).strip(),
            account_name=subs_addr or nick_name,
        )
        if str(item.get("defaultFlag") or "").upper() == "Y":
            default_accounts.append(account)
        else:
            other_accounts.append(account)

    return [*default_accounts, *other_accounts]


class TowngasApiClient:
    """Shared client for one WeChat H5 OAuth login and all its linked accounts."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        client_id: str = DEFAULT_WECHAT_CLIENT_ID,
        org_code: str = DEFAULT_ORG_CODE,
        access_token: str = "",
        refresh_token: str = "",
        token_create_time: float = 0,
        token_expires_in: int = 7200,
        token_update_callback: TokenUpdateCallback | None = None,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
        cached_bills_by_account: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
        bill_update_callback: AccountBillUpdateCallback | None = None,
        cache_limit: int = BILL_CACHE_LIMIT,
        cached_daily_usage_by_account: Mapping[
            str, Sequence[Mapping[str, Any]]
        ]
        | None = None,
        daily_usage_update_callback: AccountDailyUsageUpdateCallback | None = None,
        daily_cache_limit: int = DAILY_USAGE_CACHE_LIMIT,
        daily_refresh_interval: int = DAILY_USAGE_REFRESH_INTERVAL,
    ) -> None:
        self._session = session
        self.org_code = normalize_org_code(org_code or DEFAULT_ORG_CODE)
        self.client_id = (
            client_id.strip() or build_wechat_client_id(self.org_code)
        )
        self._access_token = access_token.strip()
        self._refresh_token = refresh_token.strip()
        self._token_create_time = float(token_create_time or 0)
        self._token_expires_in = int(token_expires_in or 7200)
        self._token_update_callback = token_update_callback
        self._history_limit = history_limit
        self._cached_bills_by_account: dict[str, tuple[dict[str, Any], ...]] = {
            key: tuple(dict(bill) for bill in bills if isinstance(bill, Mapping))
            for key, bills in (cached_bills_by_account or {}).items()
        }
        self._bill_update_callback = bill_update_callback
        self._cache_limit = cache_limit
        self._cached_daily_usage_by_account: dict[
            str, tuple[dict[str, Any], ...]
        ] = {
            key: tuple(dict(row) for row in rows if isinstance(row, Mapping))
            for key, rows in (cached_daily_usage_by_account or {}).items()
        }
        self._daily_usage_update_callback = daily_usage_update_callback
        self._daily_cache_limit = daily_cache_limit
        self._daily_refresh_interval = daily_refresh_interval
        self._last_daily_refresh: dict[str, float] = {}
        self._refresh_lock = asyncio.Lock()

    @property
    def access_token(self) -> str:
        """Return the current H5 access token."""
        return self._access_token

    @property
    def refresh_token(self) -> str:
        """Return the current H5 refresh token."""
        return self._refresh_token

    @property
    def token_create_time(self) -> float:
        """Return the timestamp at which the current token was received."""
        return self._token_create_time

    @property
    def token_expires_in(self) -> int:
        """Return the access-token lifetime reported by the OAuth service."""
        return self._token_expires_in

    @property
    def bearer_valid(self) -> bool:
        """Return whether the access token can still be used safely."""
        if not self._access_token or not self._token_create_time:
            return False
        return self._token_create_time + self._token_expires_in - 60 > time.time()

    @property
    def bearer_remain(self) -> int:
        """Return remaining access-token lifetime in seconds."""
        if not self.bearer_valid:
            return 0
        return max(
            0,
            int(self._token_create_time + self._token_expires_in - time.time()),
        )

    @property
    def token_data(self) -> dict[str, Any]:
        """Return JSON-serializable token state for a config entry."""
        return {
            "access_token": self._access_token,
            "refresh_token": self._refresh_token,
            "token_create_time": self._token_create_time,
            "token_expires_in": self._token_expires_in,
        }

    def _apply_token_response(
        self,
        data: Mapping[str, Any],
        *,
        fallback_refresh_token: str = "",
    ) -> bool:
        """Apply an OAuth token response without logging secret values."""
        access_token = str(
            _first_value(data, "access_token", "accessToken", "token") or ""
        ).strip()
        if not access_token:
            return False

        refresh_token = str(
            _first_value(
                data,
                "refresh_token",
                "refreshToken",
                "reFreshToken",
            )
            or fallback_refresh_token
            or self._refresh_token
        ).strip()
        expires_raw = _first_value(
            data,
            "expires_in",
            "expiresIn",
            "expire_in",
        )
        try:
            expires_in = int(expires_raw or 7200)
        except (TypeError, ValueError):
            expires_in = 7200
        if expires_in <= 0:
            expires_in = 7200

        self._access_token = access_token
        self._refresh_token = refresh_token
        self._token_create_time = time.time()
        self._token_expires_in = expires_in
        return True

    async def _notify_token_update(self) -> None:
        if self._token_update_callback is not None:
            await self._token_update_callback(
                self._access_token,
                self._refresh_token,
                self._token_create_time,
                self._token_expires_in,
            )

    async def _oauth_json(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        allow_redirects: bool = True,
    ) -> dict[str, Any]:
        try:
            async with self._session.request(
                method,
                f"{BASE_URL}{path}",
                params=params,
                headers={
                    "Accept": "application/json, text/plain, */*",
                    "User-Agent": USER_AGENT,
                },
                allow_redirects=allow_redirects,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                status = response.status
                text = await response.text()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise TowngasConnectionError(
                "Unable to connect to the Towngas OAuth service"
            ) from err

        if status >= 500 or status == 429:
            raise TowngasConnectionError(
                f"Towngas OAuth service returned HTTP {status}"
            )
        try:
            body = json.loads(text) if text else {}
        except ValueError as err:
            raise TowngasApiError(
                f"Towngas OAuth service returned invalid JSON (HTTP {status})"
            ) from err
        if not isinstance(body, dict):
            raise TowngasApiError("Unexpected Towngas OAuth response")
        return body

    async def async_get_oauth_url(self) -> str:
        """Return the open.weixin.qq.com URL to encode as a QR code."""
        redirect_uri = f"{BASE_URL}/h5-gas/"
        try:
            async with self._session.get(
                f"{BASE_URL}{OAUTH_PATH}/union",
                params={
                    "clientid": self.client_id,
                    "redirectUri": redirect_uri,
                },
                headers={"User-Agent": USER_AGENT},
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                status = response.status
                location = response.headers.get("Location", "")
        except (TimeoutError, aiohttp.ClientError) as err:
            raise TowngasConnectionError(
                "Unable to obtain the Towngas WeChat OAuth URL"
            ) from err

        if status >= 500:
            raise TowngasConnectionError(
                f"Towngas OAuth service returned HTTP {status}"
            )
        if not 300 <= status < 400 or not location:
            raise TowngasApiError(
                f"Towngas OAuth service did not redirect (HTTP {status})"
            )
        return location

    async def async_exchange_auth_code(self, auth_code: str) -> dict[str, Any]:
        """Exchange the one-time H5 authorization code for OAuth tokens."""
        code = extract_auth_code(auth_code)
        if not code:
            raise TowngasAuthError("The authorization code is empty")

        timestamp = int(time.time() * 1000)
        params: dict[str, Any] = {
            "authCode": code,
            "timestamp": timestamp,
        }
        params["sign"] = build_signature(params)

        body = await self._oauth_json(
            "POST",
            f"{OAUTH_PATH}/accessToekn",
            params=params,
        )
        if not self._apply_token_response(
            body,
            fallback_refresh_token=self._refresh_token,
        ):
            raise TowngasAuthError(
                "授权码兑换失败: "
                + _error_message(
                    body,
                    "Token exchange did not return access_token",
                )
            )
        await self._notify_token_update()
        return body

    async def async_refresh_access_token(self, *, force: bool = True) -> None:
        """Refresh the H5 token and persist any rotated refresh token."""
        if not self._refresh_token:
            raise TowngasAuthError("No Towngas refresh token is available")

        async with self._refresh_lock:
            if not force and self.bearer_valid:
                return

            timestamp = int(time.time() * 1000)
            refresh_token = self._refresh_token
            signature = build_signature(
                {
                    "timestamp": timestamp,
                    "refreshToken": refresh_token,
                }
            )
            body = await self._oauth_json(
                "POST",
                f"{OAUTH_PATH}/refreshToken",
                params={
                    "timestamp": timestamp,
                    "refreshToken": refresh_token,
                    "sign": signature,
                },
            )
            if not self._apply_token_response(
                body,
                fallback_refresh_token=refresh_token,
            ):
                raise TowngasAuthError(
                    "refresh_token 已失效: "
                    + _error_message(
                        body,
                        "Token refresh did not return access_token",
                    )
                )
            await self._notify_token_update()

    async def async_ensure_token(self) -> None:
        """Refresh the access token proactively when it is near expiry."""
        if not self.bearer_valid:
            await self.async_refresh_access_token(force=False)

    async def _async_request_json(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        *,
        with_token: bool = True,
        allow_refresh: bool = True,
    ) -> dict[str, Any]:
        request_params: dict[str, Any] = dict(params or {})
        if with_token:
            await self.async_ensure_token()

        used_token = self._access_token if with_token else ""
        request_params["timestamp"] = int(time.time() * 1000)
        request_params["sign"] = build_signature(request_params)
        headers = {
            "Accept": "application/json, text/plain, */*",
            "User-Agent": USER_AGENT,
        }
        if with_token:
            headers["Authorization"] = f"Bearer {used_token}"

        try:
            async with self._session.request(
                method,
                f"{BASE_URL}{API_PATH}{path}",
                params=request_params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                status = response.status
                text = await response.text()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise TowngasConnectionError(
                "Unable to connect to the Towngas H5 portal"
            ) from err

        if status >= 500 or status == 429:
            raise TowngasConnectionError(f"Towngas H5 portal returned HTTP {status}")
        if status == 401:
            if with_token and allow_refresh and self._refresh_token:
                if self._access_token == used_token:
                    await self.async_refresh_access_token(force=True)
                return await self._async_request_json(
                    method,
                    path,
                    params,
                    with_token=with_token,
                    allow_refresh=False,
                )
            raise TowngasAuthError("Towngas H5 access token is unauthorized")

        try:
            body = json.loads(text) if text else {}
        except ValueError as err:
            raise TowngasApiError(
                f"Towngas H5 portal returned invalid JSON (HTTP {status})"
            ) from err
        if not isinstance(body, dict):
            raise TowngasApiError("Unexpected Towngas H5 portal response")

        result_code = str(body.get("resultCode", "")).strip()
        if result_code in AUTH_ERROR_CODES:
            if with_token and allow_refresh and self._refresh_token:
                if self._access_token == used_token:
                    await self.async_refresh_access_token(force=True)
                return await self._async_request_json(
                    method,
                    path,
                    params,
                    with_token=with_token,
                    allow_refresh=False,
                )
            raise TowngasAuthError(
                str(body.get("resultMsg") or "Towngas H5 access token expired")
            )

        if result_code not in {"", "0", "200"}:
            message = _error_message(
                body,
                result_code or "Unknown portal error",
            )
            raise TowngasApiError(f"Towngas H5 API error: {message}")
        return body

    async def async_get_organizations(self) -> dict[str, Any]:
        """Return organizations available for the configured WeChat channel."""
        return await self._async_request_json(
            "GET",
            "/org/orgList",
            {
                "clientid": self.client_id,
                "funCode": "",
                "lat": "",
                "lont": "",
            },
            with_token=False,
            allow_refresh=False,
        )

    async def async_query_bound_accounts(
        self,
        org_id: str,
    ) -> dict[str, Any]:
        """Return gas accounts bound to the authorized H5 user."""
        return await self._async_request_json(
            "GET",
            "/usersubs/queryBindList",
            {
                "isPay": "N",
                "orgId": org_id,
            },
        )

    async def async_discover_accounts(
        self,
        preferred_org_code: str = "",
    ) -> tuple[dict[str, str], list[TowngasAccountConfig], list[dict[str, str]]]:
        """Resolve the branch organization and discover all bound gas accounts."""
        target_code = normalize_org_code(preferred_org_code or self.org_code)
        org_response = await self.async_get_organizations()
        organizations = extract_organizations(org_response)
        if not organizations:
            raise TowngasApiError("No Towngas organization was returned for this clientid")

        primary_org = next(
            (
                item
                for item in organizations
                if item.get("orgCode", "").lower() == target_code.lower()
            ),
            organizations[0],
        )

        # Query primary org first; if empty and multiple orgs exist under the same
        # WeChat public account, also probe the remaining orgs.
        ordered_orgs = [
            primary_org,
            *(org for org in organizations if org["orgId"] != primary_org["orgId"]),
        ]
        discovered: list[TowngasAccountConfig] = []
        seen_keys: set[str] = set()
        for idx, org in enumerate(ordered_orgs):
            try:
                account_response = await self.async_query_bound_accounts(org["orgId"])
            except TowngasAuthError:
                raise
            except TowngasError as err:
                if idx == 0 and len(ordered_orgs) == 1:
                    raise
                _LOGGER.debug(
                    "Unable to query bound accounts for org %s: %s",
                    org.get("orgCode"),
                    err,
                )
                continue
            for acc in extract_bound_accounts(
                account_response,
                default_org_id=org["orgId"],
                default_org_code=org["orgCode"],
            ):
                if acc.key not in seen_keys:
                    seen_keys.add(acc.key)
                    discovered.append(acc)
            if discovered and idx == 0:
                break

        return primary_org, discovered, organizations

    async def async_pre_check(self, subs_id: str) -> dict[str, Any]:
        """Fetch balance, arrears, and latest meter/bill information."""
        body = await self._async_request_json(
            "GET",
            "/charge/preCheck",
            {"subsId": subs_id},
        )
        datas = body.get("datas")
        if not isinstance(datas, Mapping):
            raise TowngasApiError(
                "Towngas preCheck response did not contain account data"
            )
        error_code = str(datas.get("errorCode") or "").strip()
        if error_code not in {"", "0"}:
            message = datas.get("errorMsg") or datas.get("errorTitle") or error_code
            raise TowngasApiError(f"Towngas preCheck error: {message}")
        return body

    async def async_query_history(
        self,
        org_id: str,
        subs_id: str,
    ) -> dict[str, Any]:
        """Fetch recent gas fee history for one account."""
        return await self._async_request_json(
            "GET",
            "/charge/queryHistoryFee",
            {
                "orgId": org_id,
                "subsId": subs_id,
                "pageSize": HISTORY_PAGE_SIZE,
                "pageIndex": 1,
            },
        )

    async def async_get_gas_step_fee(
        self,
        subs_id: str,
        org_id: str = "",
    ) -> dict[str, Any]:
        """Fetch the current tiered gas prices for one account."""
        params: dict[str, Any] = {"subsId": subs_id}
        if org_id:
            params["orgId"] = org_id
        body = await self._async_request_json(
            "GET",
            "/charge/gasStepFee",
            params,
        )
        if not isinstance(body.get("datas"), Mapping):
            raise TowngasApiError(
                "Towngas gasStepFee response did not contain price data"
            )
        return body

    async def async_query_daily_usage(
        self,
        subs_code: str,
        org_id: str,
        begin_date: str,
        end_date: str,
    ) -> dict[str, Any]:
        """Fetch daily NB meter readings for an inclusive date range."""
        return await self._async_request_json(
            "GET",
            "/gasConsumption/queryNbuserRecordreport",
            {
                "subsCode": subs_code,
                "orgId": org_id,
                "beginTime": begin_date,
                "endTime": end_date,
            },
        )

    async def async_validate_account(self, account: TowngasAccountConfig) -> None:
        """Validate one gas account with the required endpoints."""
        if not account.org_id or not account.subs_id:
            raise TowngasApiError(
                "The Towngas organization and subscription IDs are required"
            )
        required_results = await asyncio.gather(
            self.async_pre_check(account.subs_id),
            self.async_query_history(account.org_id, account.subs_id),
            return_exceptions=True,
        )
        for result in required_results:
            if isinstance(result, BaseException):
                raise result

        try:
            await self.async_get_gas_step_fee(account.subs_id, account.org_id)
        except TowngasError as err:
            _LOGGER.debug(
                "Towngas gasStepFee unavailable for %s: %s",
                account.display_name,
                err,
            )

    async def async_fetch_snapshot(
        self,
        account: TowngasAccountConfig,
        previous: TowngasSnapshot | None = None,
    ) -> TowngasSnapshot:
        """Fetch and normalize all sensor data for one gas account."""
        account_data = await self.async_pre_check(account.subs_id)
        now_monotonic = time.monotonic()
        last_daily = self._last_daily_refresh.get(account.key)
        should_refresh_daily = (
            last_daily is None
            or now_monotonic - last_daily >= self._daily_refresh_interval
        )

        tasks: list[Awaitable[dict[str, Any]]] = [
            self.async_query_history(account.org_id, account.subs_id),
            self.async_get_gas_step_fee(account.subs_id, account.org_id),
        ]
        if should_refresh_daily:
            today = datetime.now(_CST).date()
            begin_date = today - timedelta(days=DAILY_USAGE_LOOKBACK_DAYS - 1)
            tasks.append(
                self.async_query_daily_usage(
                    account.subs_code,
                    account.org_id,
                    begin_date.isoformat(),
                    today.isoformat(),
                )
            )
        results = await asyncio.gather(*tasks, return_exceptions=True)
        history_result = results[0]
        price_result = results[1]
        daily_result = results[2] if should_refresh_daily else None
        if should_refresh_daily:
            self._last_daily_refresh[account.key] = time.monotonic()

        history_data: Mapping[str, Any] | None
        if isinstance(history_result, BaseException):
            _LOGGER.warning(
                "Unable to refresh Towngas history for %s; retaining previous bills: %s",
                account.display_name,
                history_result,
            )
            history_data = None
        else:
            history_data = history_result

        price_data: Mapping[str, Any] | None
        if isinstance(price_result, BaseException):
            _LOGGER.debug(
                "Unable to refresh Towngas gas price for %s; retaining previous price: %s",
                account.display_name,
                price_result,
            )
            price_data = None
        elif isinstance(price_result.get("datas"), Mapping):
            price_data = price_result["datas"]
        else:
            price_data = None

        cached_daily = self._cached_daily_usage_by_account.get(account.key, ()) or (
            previous.daily_usage if previous is not None else ()
        )
        merged_daily = cached_daily
        if should_refresh_daily:
            if isinstance(daily_result, BaseException):
                _LOGGER.debug(
                    "Unable to refresh Towngas daily usage for %s: %s",
                    account.display_name,
                    daily_result,
                )
            elif isinstance(daily_result, Mapping):
                fresh_daily = normalize_daily_usage_rows(daily_result)
                merged_daily = merge_daily_usage(
                    fresh_daily,
                    cached_daily,
                    limit=self._daily_cache_limit,
                )
                if (
                    merged_daily
                    != self._cached_daily_usage_by_account.get(account.key, ())
                    and self._daily_usage_update_callback is not None
                ):
                    try:
                        await self._daily_usage_update_callback(
                            account.key, merged_daily
                        )
                    except Exception:
                        _LOGGER.exception(
                            "Unable to persist Towngas daily usage cache for %s",
                            account.display_name,
                        )
                self._cached_daily_usage_by_account[account.key] = merged_daily

        snapshot = normalize_h5_snapshot(
            account_name=account.account_name,
            org_code=account.org_code,
            subs_code=account.subs_code,
            account_data=account_data,
            history_data=history_data,
            history_limit=self._history_limit,
            gas_price_data=price_data,
            fallback_bills=previous.bills if previous is not None else (),
            fallback_gas_price=previous.gas_price if previous is not None else None,
            daily_usage=merged_daily,
        )

        cached_bills = self._cached_bills_by_account.get(account.key, ())
        if snapshot.bills or cached_bills:
            merged_bills = merge_bill_history(
                snapshot.bills,
                cached_bills,
                limit=self._cache_limit,
            )
            changed = merged_bills != cached_bills
            if changed and self._bill_update_callback is not None:
                try:
                    await self._bill_update_callback(account.key, merged_bills)
                except Exception:
                    _LOGGER.exception(
                        "Unable to persist Towngas bill cache for %s",
                        account.display_name,
                    )
            self._cached_bills_by_account[account.key] = merged_bills
            snapshot = replace(snapshot, bills=merged_bills)

        return snapshot

    async def async_fetch_all_snapshots(
        self,
        accounts: Sequence[TowngasAccountConfig],
        previous: Mapping[str, TowngasSnapshot] | None = None,
    ) -> dict[str, TowngasSnapshot]:
        """Fetch snapshots for all linked accounts sequentially."""
        snapshots: dict[str, TowngasSnapshot] = {}
        last_error: Exception | None = None
        prev_map = previous or {}

        for account in accounts:
            try:
                snapshots[account.key] = await self.async_fetch_snapshot(
                    account,
                    previous=prev_map.get(account.key),
                )
            except TowngasAuthError:
                raise
            except (TowngasConnectionError, TowngasApiError) as err:
                _LOGGER.warning(
                    "Failed to update Towngas account %s (%s): %s",
                    account.display_name,
                    account.subs_code,
                    err,
                )
                last_error = err

        if not snapshots and last_error is not None:
            raise last_error

        return snapshots
