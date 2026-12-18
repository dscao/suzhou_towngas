"""Tests for pure WeChat H5 OAuth/API helpers."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
import types
import unittest
from pathlib import Path
from typing import Any

COMPONENT_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "towngas"
PACKAGE_NAME = "_towngas_api_test"
PACKAGE = types.ModuleType(PACKAGE_NAME)
PACKAGE.__path__ = [str(COMPONENT_DIR)]
sys.modules[PACKAGE_NAME] = PACKAGE


def _load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE_NAME}.{name}",
        COMPONENT_DIR / filename,
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CONST = _load_module("const", "const.py")
MODEL = _load_module("model", "model.py")
API = _load_module("api", "api.py")


class ApiHelperTests(unittest.TestCase):
    def test_build_signature(self) -> None:
        self.assertEqual(
            API.build_signature(
                {
                    "timestamp": 1700000000000,
                    "refreshToken": "test-refresh-token",
                    "skip": "",
                }
            ),
            "7BA7B6FB8DD34E61C55AFD8A396516E5",
        )

    def test_extract_auth_code_from_url_and_raw_value(self) -> None:
        self.assertEqual(
            API.extract_auth_code(
                "https://weixin.towngasvcc.com/h5-gas/"
                "?authCode=abc123&other=1#wechat_redirect"
            ),
            "abc123",
        )
        self.assertEqual(
            API.extract_auth_code(
                "https://weixin.towngasvcc.com/h5-gas/?code=from-code&other=1"
            ),
            "from-code",
        )
        self.assertEqual(API.extract_auth_code("raw%2Bcode"), "raw+code")
        self.assertEqual(API.extract_auth_code("authCode=abc&x=1"), "abc")

    def test_extract_organizations(self) -> None:
        organizations = API.extract_organizations(
            {
                "resultCode": "0",
                "datas": [
                    {
                        "orgId": "org-1",
                        "orgCode": "SU0105",
                        "orgName": "苏州港华燃气有限公司",
                        "shortName": "苏州港华",
                    }
                ],
            }
        )
        self.assertEqual(organizations[0]["orgId"], "org-1")
        self.assertEqual(organizations[0]["orgCode"], "SU0105")

    def test_extract_bound_accounts_supports_nested_and_duplicate_rows(self) -> None:
        accounts = API.extract_bound_accounts(
            {
                "datas": [
                    {
                        "subsId": "subs-1",
                        "subsCode": "1400147431",
                        "subsName": "张三",
                        "desplayAddr": "苏州工业园区",
                    },
                    {
                        "subsId": "subs-1",
                        "subsCode": "1400147431",
                    },
                    {
                        "nested": {
                            "subsId": "subs-2",
                            "subsCode": "1400147432",
                        }
                    },
                ]
            }
        )
        self.assertEqual(len(accounts), 2)
        self.assertEqual(accounts[0]["subsAddr"], "苏州工业园区")
        self.assertEqual(accounts[1]["subsId"], "subs-2")

    def test_apply_token_response_preserves_existing_refresh_token(self) -> None:
        client = API.TowngasApiClient(
            session=None,  # type: ignore[arg-type]
            refresh_token="old-refresh",
        )
        self.assertTrue(
            client._apply_token_response(
                {
                    "access_token": "new-access",
                    "expires_in": 3600,
                }
            )
        )
        self.assertEqual(client.access_token, "new-access")
        self.assertEqual(client.refresh_token, "old-refresh")
        self.assertEqual(client.token_expires_in, 3600)

    def test_apply_token_response_accepts_rotated_refresh_token(self) -> None:
        client = API.TowngasApiClient(
            session=None,  # type: ignore[arg-type]
            refresh_token="old-refresh",
        )
        self.assertTrue(
            client._apply_token_response(
                {
                    "access_token": "new-access",
                    "refresh_token": "new-refresh",
                    "expires_in": "7200",
                }
            )
        )
        self.assertEqual(client.refresh_token, "new-refresh")
        self.assertEqual(client.token_expires_in, 7200)


class _FakeResponse:
    def __init__(self, body: dict[str, Any], status: int = 200) -> None:
        self.status = status
        self._text = json.dumps(body, ensure_ascii=False)
        self.headers: dict[str, str] = {}

    async def text(self) -> str:
        return self._text

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None


class _RoutingSession:
    def __init__(self, routes: dict[str, list[_FakeResponse]]) -> None:
        self.routes = routes
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> _FakeResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                **kwargs,
            }
        )
        for suffix, responses in self.routes.items():
            if url.endswith(suffix):
                return responses.pop(0)
        raise AssertionError(f"Unexpected URL: {url}")


class ApiAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_business_token_refreshes_and_retries(self) -> None:
        session = _RoutingSession(
            {
                "/charge/preCheck": [
                    _FakeResponse(
                        {
                            "resultCode": "20001",
                            "resultMsg": "token expired",
                        }
                    ),
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "datas": {
                                "subsCode": "1400147431",
                                "savingSum": "20.00",
                            },
                        }
                    ),
                ],
                "/refreshToken": [
                    _FakeResponse(
                        {
                            "access_token": "new-access",
                            "refresh_token": "new-refresh",
                            "expires_in": 7200,
                        }
                    )
                ],
            }
        )
        updates: list[tuple[str, str, float, int]] = []

        async def _store_tokens(
            access_token: str,
            refresh_token: str,
            create_time: float,
            expires_in: int,
        ) -> None:
            updates.append((access_token, refresh_token, create_time, expires_in))

        client = API.TowngasApiClient(
            session,
            access_token="old-access",
            refresh_token="old-refresh",
            token_create_time=time.time(),
            token_expires_in=7200,
            token_update_callback=_store_tokens,
        )

        body = await client.async_pre_check("subs-1")
        self.assertEqual(body["datas"]["savingSum"], "20.00")
        self.assertEqual(client.access_token, "new-access")
        self.assertEqual(client.refresh_token, "new-refresh")
        self.assertEqual(updates[0][0:2], ("new-access", "new-refresh"))
        pre_check_calls = [
            call for call in session.calls if call["url"].endswith("/charge/preCheck")
        ]
        self.assertEqual(
            pre_check_calls[0]["headers"]["Authorization"],
            "Bearer old-access",
        )
        self.assertEqual(
            pre_check_calls[1]["headers"]["Authorization"],
            "Bearer new-access",
        )
        self.assertIn("sign", pre_check_calls[1]["params"])

    async def test_fetch_snapshot_uses_precheck_and_history(self) -> None:
        saved_bills: list[tuple[dict[str, Any], ...]] = []
        saved_daily_usage: list[tuple[dict[str, Any], ...]] = []

        async def _store_updates(
            bills: tuple[dict[str, Any], ...],
        ) -> None:
            saved_bills.append(bills)

        async def _store_daily_updates(
            rows: tuple[dict[str, Any], ...],
        ) -> None:
            saved_daily_usage.append(rows)

        session = _RoutingSession(
            {
                "/charge/preCheck": [
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "datas": {
                                "subsCode": "1400147431",
                                "savingSum": "20.00",
                                "totalGasFee": "12.30",
                                "totalBizFee": "0",
                                "readingRptList": [
                                    {
                                        "currReading": "1016.5",
                                        "recordDate": "2026-12-01",
                                        "resId": "METER-001",
                                    }
                                ],
                            },
                        }
                    )
                ],
                "/charge/queryHistoryFee": [
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "datas": [
                                {
                                    "yrMonth": "2026-11",
                                    "gasFeeList": [
                                        {
                                            "feetype": "燃气费",
                                            "chrgSum": "88.60",
                                            "amount": "16.5",
                                        }
                                    ],
                                }
                            ],
                        }
                    )
                ],
                "/charge/gasStepFee": [
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "datas": {
                                "buyamount": "450",
                                "stepList": [
                                    {
                                        "maxMount": "300",
                                        "price": "2.75",
                                        "stepName": "第一阶梯",
                                    },
                                    {
                                        "maxMount": "600",
                                        "price": "3.02",
                                        "stepName": "第二阶梯",
                                    },
                                ],
                            },
                        }
                    )
                ],
                "/gasConsumption/queryNbuserRecordreport": [
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "resultMsg": "ok",
                            "datas": [
                                {
                                    "reportDate": "2026-12-01",
                                    "price": "3.05",
                                    "beginReading": "1000",
                                    "endReading": "1008",
                                    "gasVolume": "8.0",
                                },
                                {
                                    "reportDate": "2026-12-02",
                                    "price": "3.05",
                                    "beginReading": "1008",
                                    "endReading": "1016.5",
                                    "gasVolume": "8.5",
                                },
                            ],
                        }
                    )
                ],
            }
        )
        client = API.TowngasApiClient(
            session,
            access_token="valid-access",
            refresh_token="valid-refresh",
            token_create_time=time.time(),
            token_expires_in=7200,
            org_id="org-1",
            org_code="SU0105",
            subs_id="subs-1",
            subs_code="1400147431",
            cached_bills=[
                {
                    "billing_month": "2026-09",
                    "fee_type": "G",
                    "billing_id": "G-09",
                    "amount": 60.0,
                    "gas_usage_m3": 12.0,
                }
            ],
            bill_update_callback=_store_updates,
            daily_usage_update_callback=_store_daily_updates,
        )

        snapshot = await client.async_fetch_snapshot()
        self.assertEqual(snapshot.balance, 20.0)
        self.assertEqual(snapshot.arrears, 12.3)
        self.assertEqual(snapshot.latest_gas_bill["amount"], 88.6)
        self.assertEqual(snapshot.meter_reading, 1016.5)
        self.assertEqual(snapshot.current_gas_price, 3.02)
        self.assertEqual(len(snapshot.bills), 2)
        self.assertEqual(snapshot.bills[1]["billing_month"], "2026-09")
        self.assertEqual(len(saved_bills), 1)
        self.assertEqual(len(saved_bills[0]), 2)
        self.assertEqual(len(snapshot.daily_usage), 2)
        self.assertEqual(snapshot.latest_daily_usage["date"], "2026-12-02")
        self.assertEqual(snapshot.latest_daily_usage["gas_usage_m3"], 8.5)
        self.assertEqual(len(saved_daily_usage), 1)

    async def test_fetch_snapshot_preserves_previous_optional_data(self) -> None:
        previous = API.TowngasSnapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            balance=20.0,
            arrears=0.0,
            bills=(
                {
                    "billing_month": "2026-10",
                    "fee_type": "G",
                    "amount": 75.0,
                    "gas_usage_m3": 15.0,
                },
            ),
            current_gas_price=2.75,
            gas_price={"buyamount": 100.0, "currentPrice": 2.75},
            daily_usage=(
                {
                    "date": "2026-12-01",
                    "gas_usage_m3": 8.0,
                },
            ),
        )
        session = _RoutingSession(
            {
                "/charge/preCheck": [
                    _FakeResponse(
                        {
                            "resultCode": "0",
                            "datas": {
                                "subsCode": "1400147431",
                                "savingSum": "25.00",
                            },
                        }
                    )
                ],
                "/charge/queryHistoryFee": [
                    _FakeResponse({}, status=500),
                ],
                "/charge/gasStepFee": [
                    _FakeResponse({}, status=503),
                ],
                "/gasConsumption/queryNbuserRecordreport": [
                    _FakeResponse({}, status=503),
                ],
            }
        )
        client = API.TowngasApiClient(
            session,
            access_token="valid-access",
            refresh_token="valid-refresh",
            token_create_time=time.time(),
            token_expires_in=7200,
            org_id="org-1",
            org_code="SU0105",
            subs_id="subs-1",
            subs_code="1400147431",
        )

        snapshot = await client.async_fetch_snapshot(previous=previous)
        self.assertEqual(snapshot.balance, 25.0)
        self.assertEqual(snapshot.bills, previous.bills)
        self.assertEqual(snapshot.current_gas_price, 2.75)
        self.assertEqual(snapshot.gas_price, previous.gas_price)
        self.assertEqual(snapshot.daily_usage, previous.daily_usage)


if __name__ == "__main__":
    unittest.main()
