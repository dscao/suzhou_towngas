"""Tests for Towngas WeChat H5 response normalization."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

MODEL_PATH = (
    Path(__file__).resolve().parents[1] / "custom_components" / "towngas" / "model.py"
)
SPEC = importlib.util.spec_from_file_location("towngas_model", MODEL_PATH)
assert SPEC and SPEC.loader
MODEL = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODEL
SPEC.loader.exec_module(MODEL)

as_amount = MODEL.as_amount
calculate_gas_totals = MODEL.calculate_gas_totals
cached_bills_from_store = MODEL.cached_bills_from_store
daily_usage_for_chart = MODEL.daily_usage_for_chart
daily_usage_from_store = MODEL.daily_usage_from_store
format_gas_usage_summary = MODEL.format_gas_usage_summary
history_bills_for_chart = MODEL.history_bills_for_chart
merge_bill_history = MODEL.merge_bill_history
merge_daily_usage = MODEL.merge_daily_usage
normalize_daily_usage_rows = MODEL.normalize_daily_usage_rows
normalize_gas_price = MODEL.normalize_gas_price
normalize_h5_bill = MODEL.normalize_h5_bill
normalize_h5_bills = MODEL.normalize_h5_bills
normalize_h5_snapshot = MODEL.normalize_h5_snapshot


class ModelTests(unittest.TestCase):
    def test_amount_conversion(self) -> None:
        self.assertEqual(as_amount("￥1,234.50 元"), 1234.5)
        self.assertEqual(as_amount(12), 12.0)
        self.assertIsNone(as_amount("--"))
        self.assertIsNone(as_amount(None))

    def test_normalize_h5_bill_uses_yuan_amounts_and_tiers(self) -> None:
        bill = normalize_h5_bill(
            {
                "yrMonth": "2026-11",
                "feetype": "燃气费",
                "chrgSum": "88.60",
                "totalUnpaidFee": "0",
                "unpaidLateFee": "0",
                "paidSum": "10",
                "paidLateFee": "0",
                "amount": "16.5",
                "currReading": "1016.5",
                "lastReading": "1000",
                "acctShtIds": ["ABC123"],
                "stepFeeResults": [
                    {"price": "3.05", "amount": "10", "chrgSum": "30.50"},
                    {"price": "3.66", "amount": "6.5", "chrgSum": "23.79"},
                ],
            }
        )
        self.assertEqual(bill["fee_type"], "G")
        self.assertEqual(bill["amount"], 88.6)
        self.assertEqual(bill["balance_deduction"], 10.0)
        self.assertEqual(bill["gas_usage_m3"], 16.5)
        self.assertEqual(bill["unit_price_cny_per_m3"], 3.66)
        self.assertEqual(bill["unit_price_source"], "highest_applied_tier")
        self.assertEqual(
            bill["weighted_average_price_cny_per_m3"],
            5.3697,
        )
        self.assertEqual(len(bill["tariff_tiers"]), 2)
        self.assertEqual(bill["tariff_tiers"][1]["gas_usage_m3"], 6.5)
        self.assertEqual(bill["billing_id"], "ABC123")
        self.assertEqual(bill["status"], "已结清")

    def test_unit_price_falls_back_to_average(self) -> None:
        bill = normalize_h5_bill(
            {
                "yrMonth": "2026-11",
                "feetype": "燃气费",
                "chrgSum": "88.60",
                "amount": "16.5",
            }
        )
        self.assertEqual(bill["unit_price_cny_per_m3"], 5.3697)
        self.assertEqual(bill["unit_price_source"], "calculated_average")

    def test_zero_price_gas_deduction_is_not_selected_as_tariff(self) -> None:
        bill = normalize_h5_bill(
            {
                "yrMonth": "2026-11",
                "feetype": "燃气费",
                "chrgSum": "30.50",
                "amount": "12",
                "stepFeeResults": [
                    {"price": "3.05", "amount": "10", "chrgSum": "30.50"},
                    {"price": "0", "amount": "2", "chrgSum": "0"},
                ],
            }
        )
        self.assertEqual(bill["unit_price_cny_per_m3"], 3.05)
        self.assertEqual(bill["unit_price_source"], "highest_applied_tier")

    def test_merge_history_groups_and_precheck_deduplicates(self) -> None:
        history = {
            "datas": [
                {
                    "yrMonth": "2026-11",
                    "currRecordDate": "2026-11-28",
                    "gasFeeList": [
                        {
                            "feetype": "燃气费",
                            "chrgSum": "88.60",
                            "amount": "16.5",
                            "currReading": "1016.5",
                            "lastReading": "1000",
                            "acctShtIds": ["G-11"],
                        },
                        {
                            "feetype": "营业费",
                            "chrgSum": "5.00",
                            "acctShtIds": ["B-11"],
                        },
                    ],
                },
                {
                    "yrMonth": "2026-10",
                    "gasFeeList": [
                        {
                            "feetype": "燃气费",
                            "chrgSum": "75.00",
                            "amount": "15.0",
                            "currReading": "1000",
                            "lastReading": "985",
                            "acctShtIds": ["G-10"],
                        }
                    ],
                },
            ]
        }
        precheck = {
            "datas": {
                "gasFee": {
                    "gasFeeList": [
                        {
                            "yrMonth": "2026-11",
                            "feetype": "燃气费",
                            "chrgSum": "88.60",
                            "amount": "16.5",
                            "currReading": "1016.5",
                            "lastReading": "1000",
                            "acctShtIds": ["G-11"],
                        }
                    ]
                }
            }
        }
        bills = normalize_h5_bills(
            account_data=precheck,
            history_data=history,
        )
        self.assertEqual(len(bills), 3)
        self.assertEqual(bills[0]["billing_month"], "2026-11")
        self.assertEqual(bills[0]["fee_type"], "G")
        self.assertEqual(bills[1]["fee_type"], "B")
        self.assertEqual(bills[2]["billing_month"], "2026-10")

    def test_normalize_h5_snapshot(self) -> None:
        account_data = {
            "datas": {
                "subsCode": "1400147431",
                "savingSum": "20.00",
                "totalGasFee": "100.25",
                "totalBizFee": "5.50",
                "gasFee": {"gasFeeList": []},
                "bizFee": {"bizFeeList": []},
            }
        }
        history_data = {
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
            ]
        }
        result = normalize_h5_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data=account_data,
            history_data=history_data,
        )
        self.assertEqual(result.balance, 20.0)
        self.assertEqual(result.arrears, 105.75)
        self.assertEqual(result.fee_types, ("G", "B"))
        self.assertEqual(len(result.bills), 1)
        self.assertEqual(
            result.latest_bill["billing_month"],
            "2026-11",
        )

    def test_snapshot_includes_meter_reading_current_price_and_chart_rows(
        self,
    ) -> None:
        result = normalize_h5_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={
                "datas": {
                    "savingSum": "20.00",
                    "readingRptList": [
                        {
                            "currReading": "1016.5",
                            "recordDate": "2026-12-01",
                            "resId": "METER-001",
                        }
                    ],
                }
            },
            history_data={
                "datas": [
                    {
                        "yrMonth": "2026-11",
                        "currRecordDate": "2026-11-28",
                        "lastRecordDate": "2026-10-28",
                        "gasFeeList": [
                            {
                                "feetype": "燃气费",
                                "chrgSum": "88.60",
                                "amount": "16.5",
                                "currReading": "1016.5",
                                "lastReading": "1000",
                                "state": "C",
                            }
                        ],
                    }
                ]
            },
            gas_price_data={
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
                    {
                        "maxMount": "-1",
                        "price": "3.78",
                        "stepName": "第三阶梯",
                    },
                ],
            },
        )
        self.assertEqual(result.meter_reading, 1016.5)
        self.assertEqual(result.meter_reading_date, "2026-12-01")
        self.assertEqual(result.meter_number, "METER-001")
        self.assertEqual(result.current_gas_price, 3.02)
        self.assertEqual(result.gas_price["currentStepName"], "第二阶梯")

        chart_rows = history_bills_for_chart(result.bills)
        self.assertEqual(chart_rows[0]["yrMonth"], "2026-11")
        self.assertEqual(chart_rows[0]["currReading"], 1016.5)
        self.assertEqual(chart_rows[0]["lastReading"], 1000.0)
        self.assertEqual(chart_rows[0]["amount"], 16.5)
        self.assertEqual(chart_rows[0]["chrgSum"], 88.6)
        self.assertEqual(chart_rows[0]["lastRecordDate"], "2026-10-28")
        self.assertEqual(chart_rows[0]["feetype"], "燃气费")
        self.assertEqual(chart_rows[0]["state"], "C")

    def test_gas_price_selects_highest_matching_tier(self) -> None:
        price_data = {
            "buyamount": "650",
            "stepList": [
                {"maxMount": "300", "price": "2.75"},
                {"maxMount": "600", "price": "3.02"},
                {"maxMount": "-1", "price": "3.78"},
            ],
        }
        normalized = normalize_gas_price(price_data)
        self.assertEqual(normalized["currentPrice"], 3.78)
        self.assertEqual(normalized["currentStep"]["maxMount"], -1.0)

    def test_snapshot_reuses_previous_bills_and_price_on_optional_failure(
        self,
    ) -> None:
        previous = normalize_h5_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={"datas": {"savingSum": "20.00"}},
            history_data={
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
                ]
            },
            gas_price_data={
                "buyamount": "100",
                "stepList": [{"maxMount": "300", "price": "2.75"}],
            },
        )
        refreshed = normalize_h5_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={"datas": {"savingSum": "25.00"}},
            history_data=None,
            gas_price_data=None,
            fallback_bills=previous.bills,
            fallback_gas_price=previous.gas_price,
        )
        self.assertEqual(refreshed.balance, 25.0)
        self.assertEqual(refreshed.bills, previous.bills)
        self.assertEqual(refreshed.current_gas_price, 2.75)
        self.assertEqual(refreshed.gas_price, previous.gas_price)

    def test_merge_bill_history_prefers_fresh_and_preserves_cache_fields(
        self,
    ) -> None:
        cached = [
            {
                "billing_month": "2026-10",
                "fee_type": "G",
                "billing_id": "G-10",
                "amount": 75.0,
                "gas_usage_m3": 15.0,
                "previous_reading_date": "2026-09-28",
                "tariff_tiers": [{"tier": 1, "unit_price_cny_per_m3": 3.02}],
            },
            {
                "billing_month": "2026-08",
                "fee_type": "G",
                "billing_id": "G-08",
                "amount": 60.0,
                "gas_usage_m3": 12.0,
            },
        ]
        fresh = [
            {
                "billing_month": "2026-10",
                "fee_type": "G",
                "billing_id": "G-10",
                "amount": 76.0,
                "gas_usage_m3": 15.0,
            },
            {
                "billing_month": "2026-11",
                "fee_type": "G",
                "billing_id": "G-11",
                "amount": 88.6,
                "gas_usage_m3": 16.5,
            },
        ]
        merged = merge_bill_history(fresh, cached, limit=2)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["billing_month"], "2026-11")
        self.assertEqual(merged[1]["billing_month"], "2026-10")
        self.assertEqual(merged[1]["amount"], 76.0)
        self.assertEqual(merged[1]["previous_reading_date"], "2026-09-28")
        self.assertEqual(
            merged[1]["tariff_tiers"][0]["unit_price_cny_per_m3"],
            3.02,
        )

    def test_cached_bills_from_store_skips_invalid_rows(self) -> None:
        bills = cached_bills_from_store(
            {
                "bills": [
                    {
                        "billing_month": "2026-11",
                        "fee_type": "G",
                        "amount": 88.6,
                        "gas_usage_m3": 16.5,
                    },
                    {"unexpected": "row"},
                    "invalid",
                ]
            }
        )
        self.assertEqual(len(bills), 1)
        self.assertEqual(bills[0]["billing_month"], "2026-11")

    def test_normalize_and_merge_daily_usage_rows(self) -> None:
        fresh = normalize_daily_usage_rows(
            {
                "datas": [
                    {
                        "reportDate": "2026-12-02",
                        "price": "3.05",
                        "beginReading": "100.0",
                        "endReading": "101.2",
                        "gasVolume": "1.2",
                    },
                    {
                        "reportDate": "2026/12/01",
                        "price": "3.05",
                        "beginReading": "99.0",
                        "endReading": "100.0",
                        "gasVolume": "1.0",
                    },
                    {"reportDate": "2026-12-03"},
                ]
            }
        )
        cached = (
            {
                "date": "2026-12-01",
                "gas_usage_m3": 0.9,
                "unit_price_cny_per_m3": 3.05,
            },
            {
                "date": "2026-11-30",
                "gas_usage_m3": 0.8,
                "unit_price_cny_per_m3": 3.05,
            },
        )
        merged = merge_daily_usage(fresh, cached, limit=2)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["date"], "2026-12-01")
        self.assertEqual(merged[0]["gas_usage_m3"], 1.0)
        self.assertEqual(merged[0]["begin_reading_m3"], 99.0)
        self.assertEqual(merged[1]["date"], "2026-12-02")
        self.assertEqual(merged[1]["gas_usage_m3"], 1.2)

        restored = daily_usage_from_store({"dailyUsage": list(merged)})
        self.assertEqual(restored, merged)
        restored_one = daily_usage_from_store(
            {"dailyUsage": list(merged)},
            limit=1,
        )
        self.assertEqual(restored_one, merged[-1:])
        chart_rows = daily_usage_for_chart(merged, limit=1)
        self.assertEqual(
            chart_rows,
            [
                {
                    "date": "2026-12-02",
                    "gas_usage_m3": 1.2,
                    "unit_price_cny_per_m3": 3.05,
                }
            ],
        )

    def test_arrears_fall_back_to_unpaid_fee_rows(self) -> None:
        result = normalize_h5_snapshot(
            account_name="",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={
                "datas": {
                    "savingSum": "1.00",
                    "gasFee": {
                        "gasFeeList": [
                            {"totalUnpaidFee": "12.30"},
                            {"totalUnpaidFee": "0"},
                        ]
                    },
                    "bizFee": {
                        "bizFeeList": [
                            {"totalUnpaidFee": "3.20"},
                        ]
                    },
                }
            },
            history_data={"datas": []},
        )
        self.assertEqual(result.arrears, 15.5)
        self.assertEqual(result.fee_types, ("G", "B"))

    def test_latest_gas_bill_skips_business_fee(self) -> None:
        result = normalize_h5_snapshot(
            account_name="Home",
            org_code="SU0105",
            subs_code="1400147431",
            account_data={"datas": {}},
            history_data={
                "datas": [
                    {
                        "yrMonth": "2026-12",
                        "gasFeeList": [
                            {
                                "feetype": "营业费",
                                "chrgSum": "10.00",
                            }
                        ],
                    },
                    {
                        "yrMonth": "2026-11",
                        "gasFeeList": [
                            {
                                "feetype": "燃气费",
                                "chrgSum": "88.60",
                                "amount": "16.5",
                            }
                        ],
                    },
                ]
            },
        )
        self.assertEqual(result.latest_bill["billing_month"], "2026-12")
        self.assertEqual(
            result.latest_gas_bill["billing_month"],
            "2026-11",
        )

    def test_gas_usage_summary_uses_recent_six_gas_bills(self) -> None:
        bills = [
            {
                "billing_month": f"2026-{month:02d}",
                "fee_type": "G",
                "gas_usage_m3": 38.0 + month,
                "amount": 114.76 + month,
                "weighted_average_price_cny_per_m3": 3.02,
            }
            for month in range(1, 8)
        ]
        bills.append(
            {
                "billing_month": "2026-12",
                "fee_type": "B",
                "gas_usage_m3": 1.0,
                "amount": 10.0,
                "weighted_average_price_cny_per_m3": 10.0,
            }
        )

        summary = format_gas_usage_summary(bills)
        assert summary is not None
        lines = summary.splitlines()
        self.assertEqual(len(lines), 6)
        self.assertEqual(
            lines[0],
            "202607：3.02/m³ x 45.0m³ = ￥121.76",
        )
        self.assertTrue(all("202612：" not in line for line in lines))

    def test_gas_totals_use_recent_six_and_filter_current_year(self) -> None:
        bills = [
            {
                "billing_month": "2026-12",
                "fee_type": "G",
                "gas_usage_m3": 30.0,
                "amount": 90.0,
            },
            {
                "billing_month": "2026-10",
                "fee_type": "G",
                "gas_usage_m3": 20.0,
                "amount": 60.0,
            },
            {
                "billing_month": "2025-12",
                "fee_type": "G",
                "gas_usage_m3": 10.0,
                "amount": 30.0,
            },
            {
                "billing_month": "2025-10",
                "fee_type": "G",
                "gas_usage_m3": 9.0,
                "amount": 27.0,
            },
            {
                "billing_month": "2025-08",
                "fee_type": "G",
                "gas_usage_m3": 8.0,
                "amount": 24.0,
            },
            {
                "billing_month": "2025-06",
                "fee_type": "G",
                "gas_usage_m3": 7.0,
                "amount": 21.0,
            },
            {
                "billing_month": "2025-04",
                "fee_type": "G",
                "gas_usage_m3": 100.0,
                "amount": 300.0,
            },
            {
                "billing_month": "2026-11",
                "fee_type": "B",
                "gas_usage_m3": 200.0,
                "amount": 600.0,
            },
        ]

        totals = calculate_gas_totals(bills, current_year=2026)
        self.assertEqual(totals.usage_m3, 84.0)
        self.assertEqual(totals.cost, 252.0)
        self.assertEqual(len(totals.bills), 6)
        self.assertEqual(totals.current_year_usage_m3, 50.0)
        self.assertEqual(totals.current_year_cost, 150.0)
        self.assertEqual(len(totals.current_year_bills), 2)

    def test_current_year_totals_are_zero_without_matching_bills(self) -> None:
        totals = calculate_gas_totals(
            [
                {
                    "billing_month": "2025-12",
                    "fee_type": "G",
                    "gas_usage_m3": 10.0,
                    "amount": 30.0,
                }
            ],
            current_year=2026,
        )
        self.assertEqual(totals.usage_m3, 10.0)
        self.assertEqual(totals.current_year_usage_m3, 0.0)
        self.assertEqual(totals.current_year_cost, 0.0)


if __name__ == "__main__":
    unittest.main()
