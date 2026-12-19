"""Data models and WeChat H5 response normalization for Towngas."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from collections.abc import Sequence as _Sequence
from .const import (
    CONF_ACCOUNT_NAME as _CONF_ACCOUNT_NAME,
    CONF_ORG_CODE as _CONF_ORG_CODE,
    CONF_ORG_ID as _CONF_ORG_ID,
    CONF_SUBS_CODE as _CONF_SUBS_CODE,
    CONF_SUBS_ID as _CONF_SUBS_ID,
)
from .orgs import get_org_name as _get_org_name, normalize_org_code as _normalize_org_code


_AMOUNT_CLEANUP = re.compile(r"[,\s¥￥元]")


def as_amount(value: Any) -> float | None:
    """Convert a portal amount to yuan while preserving an unknown value."""
    return as_number(value, 2)


def as_number(value: Any, precision: int) -> float | None:
    """Convert a portal number while preserving an unknown value."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(float(value), precision)

    text = _AMOUNT_CLEANUP.sub("", str(value))
    if not text or text in {"-", "--", "暂无"}:
        return None
    try:
        return round(float(text), precision)
    except ValueError:
        return None


def _pick(data: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _normalize_tariff_tiers(value: Any) -> list[dict[str, Any]]:
    """Normalize the H5 billing page's gas tariff tier breakdown."""
    if not isinstance(value, list):
        return []

    tiers: list[dict[str, Any]] = []
    for index, tier in enumerate(value):
        if not isinstance(tier, Mapping):
            continue
        normalized = {
            "tier": index + 1,
            "unit_price_cny_per_m3": as_number(
                _pick(tier, "price", "unitPrice"),
                4,
            ),
            "gas_usage_m3": as_amount(_pick(tier, "amount", "gasAmount", "usage")),
            "amount": as_amount(_pick(tier, "chrgSum", "totalChrgSum", "amountFee")),
        }
        tiers.append(
            {key: item for key, item in normalized.items() if item not in (None, "")}
        )
    return tiers


def _normalize_fee_type(raw: Any) -> str | None:
    """Map the H5 Chinese fee labels to stable short fee codes."""
    if raw in (None, ""):
        return None
    text = str(raw).strip()
    upper = text.upper()
    if upper in {"G", "GAS"} or "燃气" in text or text == "气费":
        return "G"
    if upper in {"B", "BIZ"} or "营业" in text or "BUSINESS" in upper:
        return "B"
    if "违约" in text or "LATE" in upper:
        return "L"
    return upper or text


def _is_gas_bill(bill: Mapping[str, Any]) -> bool:
    """Return whether a normalized bill contains gas usage."""
    fee_type = bill.get("fee_type")
    if fee_type:
        return fee_type == "G"
    return "gas_usage_m3" in bill or bool(bill.get("tariff_tiers"))


def _billing_month_digits(bill: Mapping[str, Any]) -> str:
    """Return a YYYYMM billing month from a normalized bill."""
    return re.sub(r"\D", "", str(bill.get("billing_month", "")))[:6]


def select_recent_gas_bills(
    bills: Iterable[Mapping[str, Any]],
    limit: int = 6,
) -> tuple[dict[str, Any], ...]:
    """Select the most recent gas bills by billing month."""
    gas_bills = [
        bill for bill in bills if isinstance(bill, Mapping) and _is_gas_bill(bill)
    ]
    gas_bills.sort(
        key=lambda bill: str(bill.get("billing_month", "")),
        reverse=True,
    )
    return tuple(gas_bills[:limit])


@dataclass(frozen=True, slots=True)
class GasUsageTotals:
    """Totals calculated from the most recent gas billing periods."""

    current_year: int
    bills: tuple[dict[str, Any], ...]
    usage_m3: float
    cost: float
    current_year_bills: tuple[dict[str, Any], ...]
    current_year_usage_m3: float
    current_year_cost: float


def calculate_gas_totals(
    bills: Iterable[Mapping[str, Any]],
    current_year: int,
    limit: int = 6,
) -> GasUsageTotals:
    """Calculate rolling and current-year gas totals from recent bills."""
    recent_bills = select_recent_gas_bills(bills, limit)
    current_year_bills = tuple(
        bill
        for bill in recent_bills
        if _billing_month_digits(bill)[:4] == str(current_year)
    )
    return GasUsageTotals(
        current_year=current_year,
        bills=recent_bills,
        usage_m3=round(
            sum(
                bill["gas_usage_m3"]
                for bill in recent_bills
                if isinstance(bill.get("gas_usage_m3"), (int, float))
            ),
            2,
        ),
        cost=round(
            sum(
                bill["amount"]
                for bill in recent_bills
                if isinstance(bill.get("amount"), (int, float))
            ),
            2,
        ),
        current_year_bills=current_year_bills,
        current_year_usage_m3=round(
            sum(
                bill["gas_usage_m3"]
                for bill in current_year_bills
                if isinstance(bill.get("gas_usage_m3"), (int, float))
            ),
            2,
        ),
        current_year_cost=round(
            sum(
                bill["amount"]
                for bill in current_year_bills
                if isinstance(bill.get("amount"), (int, float))
            ),
            2,
        ),
    )


def format_gas_usage_summary(
    bills: Iterable[Mapping[str, Any]],
    limit: int = 6,
) -> str | None:
    """Format recent gas bills into a compact multi-line summary."""
    gas_bills = [
        bill for bill in bills if isinstance(bill, Mapping) and _is_gas_bill(bill)
    ]
    gas_bills.sort(
        key=lambda bill: str(bill.get("billing_month", "")),
        reverse=True,
    )

    lines: list[str] = []
    for bill in gas_bills:
        billing_month = _billing_month_digits(bill)
        usage = bill.get("gas_usage_m3")
        amount = bill.get("amount")
        unit_price = bill.get(
            "weighted_average_price_cny_per_m3",
            bill.get("unit_price_cny_per_m3"),
        )
        if (
            len(billing_month) != 6
            or not isinstance(usage, (int, float))
            or not isinstance(amount, (int, float))
            or not isinstance(unit_price, (int, float))
        ):
            continue
        lines.append(
            f"{billing_month}：{unit_price:.2f}/m³ x {usage:.1f}m³ = ￥{amount:.2f}"
        )
        if len(lines) >= limit:
            break

    return "\n".join(lines) or None


def normalize_h5_bill(
    bill: Mapping[str, Any],
    *,
    billing_month: Any = None,
) -> dict[str, Any]:
    """Return a stable representation of one H5 gas or business-fee bill."""
    raw_fee_type = _pick(bill, "feeType", "fee_type", "feetype")
    fee_type = _normalize_fee_type(raw_fee_type)
    charge = as_amount(_pick(bill, "chrgSum", "totalChrgSum", "amountFee", "totalFee"))
    unpaid = as_amount(_pick(bill, "totalUnpaidFee", "unpaidFee", "unpaidAmount"))
    late_fee = as_amount(_pick(bill, "unpaidLateFee", "lateFee", "unpaidFine"))
    paid = as_amount(_pick(bill, "paidSum", "balanceDeduction"))
    paid_late = as_amount(_pick(bill, "paidLateFee"))
    balance_deduction = (
        round((paid or 0.0) + (paid_late or 0.0), 2)
        if paid is not None or paid_late is not None
        else None
    )

    state = str(_pick(bill, "state", "statusCode") or "").strip()
    state_name = _pick(bill, "stateName", "statusName")
    if unpaid is None and state.upper() == "I" and charge is not None:
        unpaid = charge
    elif unpaid is None and state.upper() == "C":
        unpaid = 0.0

    if state_name:
        status = str(state_name)
    elif unpaid is not None:
        status = "未结清" if unpaid > 0 else "已结清"
    elif state.upper() == "I":
        status = "未结清"
    elif state.upper() == "C":
        status = "已结清"
    else:
        status = None

    gas_usage = as_amount(_pick(bill, "amount", "gasAmount", "usage"))
    tariff_tiers = _normalize_tariff_tiers(_pick(bill, "stepFeeResults", "stepFeeRes"))
    applied_tiers = [
        tier
        for tier in tariff_tiers
        if isinstance(tier.get("unit_price_cny_per_m3"), (int, float))
        and tier["unit_price_cny_per_m3"] > 0
        and (tier.get("gas_usage_m3") is None or tier["gas_usage_m3"] > 0)
    ]
    weighted_unit_price = (
        as_number(charge / gas_usage, 4)
        if charge is not None and gas_usage is not None and gas_usage > 0
        else None
    )
    if applied_tiers:
        unit_price = applied_tiers[-1]["unit_price_cny_per_m3"]
        unit_price_source = "highest_applied_tier"
    else:
        unit_price = weighted_unit_price
        unit_price_source = "calculated_average" if unit_price is not None else None

    raw_billing_id = _pick(bill, "acctShtIds", "acctshCode", "billCode", "id")
    if isinstance(raw_billing_id, list):
        billing_id = "|".join(str(item) for item in raw_billing_id)
    else:
        billing_id = raw_billing_id

    result: dict[str, Any] = {
        "billing_month": _pick(bill, "yrMonth", "billMonth", "month") or billing_month,
        "fee_type": fee_type,
        "fee_type_name": raw_fee_type,
        "amount": charge,
        "unpaid_amount": unpaid,
        "late_fee": late_fee,
        "balance_deduction": balance_deduction,
        "gas_usage_m3": gas_usage,
        "unit_price_cny_per_m3": unit_price,
        "unit_price_source": unit_price_source,
        "weighted_average_price_cny_per_m3": weighted_unit_price,
        "tariff_tiers": tariff_tiers,
        "current_reading_m3": as_amount(_pick(bill, "currReading", "currentReading")),
        "previous_reading_m3": as_amount(_pick(bill, "lastReading", "previousReading")),
        "billing_id": billing_id,
        "status": status,
        "status_code": state or None,
        "meter_number": _pick(bill, "resCode", "resId", "meterNo"),
        "current_reading_date": _pick(
            bill, "currRecordDate", "currentReadingDate", "currReadingDate"
        ),
        "previous_reading_date": _pick(
            bill, "lastRecordDate", "previousReadingDate", "lastReadingDate"
        ),
    }
    return {key: value for key, value in result.items() if value not in (None, "", [])}


def _history_bill_mappings(
    history_data: Mapping[str, Any],
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Return (bill, month-group) pairs from queryHistoryFee."""
    result: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    datas = history_data.get("datas")
    if isinstance(datas, list):
        for item in datas:
            if not isinstance(item, Mapping):
                continue
            fees = item.get("gasFeeList")
            if isinstance(fees, list):
                for fee in fees:
                    if isinstance(fee, Mapping):
                        result.append((fee, item))
            elif _pick(item, "chrgSum", "feetype", "feeType") is not None:
                result.append((item, item))
    elif isinstance(datas, Mapping):
        fees = datas.get("gasFeeList")
        if isinstance(fees, list):
            for fee in fees:
                if isinstance(fee, Mapping):
                    result.append((fee, datas))
    return result


def _precheck_bill_mappings(
    account_data: Mapping[str, Any],
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Return gas and business-fee bills embedded in preCheck."""
    datas = account_data.get("datas")
    if not isinstance(datas, Mapping):
        return []

    result: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
    for parent_key in ("gasFee", "bizFee"):
        parent = datas.get(parent_key)
        if not isinstance(parent, Mapping):
            continue
        for list_key in ("gasFeeList", "bizFeeList", "feeList"):
            fees = parent.get(list_key)
            if not isinstance(fees, list):
                continue
            for fee in fees:
                if isinstance(fee, Mapping):
                    result.append((fee, parent))
    return result


def _bill_identity(bill: Mapping[str, Any]) -> tuple[Any, ...]:
    """Return a deduplication key shared by preCheck and history rows."""
    return (
        _billing_month_digits(bill),
        bill.get("fee_type"),
        bill.get("billing_id")
        or (
            bill.get("gas_usage_m3"),
            bill.get("amount"),
        ),
    )


def normalize_h5_bills(
    *,
    account_data: Mapping[str, Any],
    history_data: Mapping[str, Any],
    limit: int = 12,
) -> tuple[dict[str, Any], ...]:
    """Merge and normalize bills from preCheck and queryHistoryFee."""
    bills: list[dict[str, Any]] = []
    for source in (
        _history_bill_mappings(history_data),
        _precheck_bill_mappings(account_data),
    ):
        for bill, group in source:
            merged = dict(bill)
            for key in (
                "yrMonth",
                "currRecordDate",
                "lastRecordDate",
                "resCode",
                "stateName",
            ):
                value = group.get(key)
                if merged.get(key) in (None, "") and value not in (None, ""):
                    merged[key] = value
            normalized = normalize_h5_bill(
                merged,
                billing_month=group.get("yrMonth"),
            )
            if normalized:
                bills.append(normalized)

    bills.sort(
        key=lambda bill: (
            str(bill.get("billing_month", "")),
            bill.get("fee_type") == "G",
        ),
        reverse=True,
    )
    deduplicated: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for bill in bills:
        identity = _bill_identity(bill)
        if identity in seen:
            continue
        seen.add(identity)
        deduplicated.append(bill)
        if len(deduplicated) >= limit:
            break
    return tuple(deduplicated)


def merge_bill_history(
    fresh_bills: Iterable[Mapping[str, Any]],
    cached_bills: Iterable[Mapping[str, Any]],
    *,
    limit: int = 36,
) -> tuple[dict[str, Any], ...]:
    """Merge fresh and cached bills, with fresh fields taking precedence."""
    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for source in (cached_bills, fresh_bills):
        for bill in source:
            if not isinstance(bill, Mapping):
                continue
            identity = _bill_identity(bill)
            combined = dict(merged.get(identity, {}))
            for key, value in bill.items():
                if value not in (None, "", []):
                    combined[key] = value
            if combined:
                merged[identity] = combined

    bills = list(merged.values())
    bills.sort(
        key=lambda bill: (
            str(bill.get("billing_month", "")),
            bill.get("fee_type") == "G",
        ),
        reverse=True,
    )
    return tuple(bills[:limit])


def cached_bills_from_store(payload: Any) -> tuple[dict[str, Any], ...]:
    """Extract validated bill rows from a persisted Store payload."""
    raw: Any = payload
    if isinstance(payload, Mapping):
        raw = payload.get("bills", [])
    if not isinstance(raw, list):
        return ()
    bills: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        if not any(
            key in item
            for key in (
                "billing_month",
                "fee_type",
                "amount",
                "gas_usage_m3",
            )
        ):
            continue
        bills.append(dict(item))
    return tuple(bills)


def _normalize_date(value: Any) -> str | None:
    """Return an ISO date from YYYY-MM-DD or a longer date string."""
    if value in (None, ""):
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) < 8:
        return None
    return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"


def normalize_daily_usage_rows(value: Any) -> tuple[dict[str, Any], ...]:
    """Normalize rows from queryNbuserRecordreport or a persisted cache."""
    raw: Any = value
    if isinstance(value, Mapping):
        raw = value.get("datas", [])
    if not isinstance(raw, list):
        return ()

    rows: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        date = _normalize_date(
            _pick(item, "reportDate", "date", "readingDate", "report_date")
        )
        gas_usage = as_amount(
            _pick(
                item,
                "gasVolume",
                "gas_usage_m3",
                "gasUsage",
                "amount",
                "usage",
            )
        )
        if date is None or gas_usage is None:
            continue
        row = {
            "date": date,
            "gas_usage_m3": gas_usage,
            "unit_price_cny_per_m3": as_number(
                _pick(item, "price", "unitPrice", "unit_price_cny_per_m3"),
                4,
            ),
            "begin_reading_m3": as_amount(
                _pick(item, "beginReading", "startReading", "begin_reading_m3")
            ),
            "end_reading_m3": as_amount(
                _pick(item, "endReading", "currentReading", "end_reading_m3")
            ),
        }
        rows.append({key: item for key, item in row.items() if item not in (None, "")})
    rows.sort(key=lambda item: item["date"])
    return tuple(rows)


def merge_daily_usage(
    fresh_rows: Iterable[Mapping[str, Any]],
    cached_rows: Iterable[Mapping[str, Any]],
    *,
    limit: int = 365,
) -> tuple[dict[str, Any], ...]:
    """Merge daily readings by date with fresh values taking precedence."""
    merged: dict[str, dict[str, Any]] = {}
    for source in (cached_rows, fresh_rows):
        for row in source:
            if not isinstance(row, Mapping):
                continue
            date = _normalize_date(row.get("date") or row.get("reportDate"))
            if date is None:
                continue
            combined = dict(merged.get(date, {}))
            for key, value in row.items():
                if key == "date":
                    continue
                if value not in (None, "", []):
                    combined[key] = value
            combined["date"] = date
            merged[date] = combined
    rows = [merged[date] for date in sorted(merged)]
    return tuple(rows[-limit:])


def daily_usage_from_store(
    payload: Any,
    *,
    limit: int = 365,
) -> tuple[dict[str, Any], ...]:
    """Extract normalized daily readings from a persisted Store payload."""
    raw: Any = payload
    if isinstance(payload, Mapping):
        raw = payload.get("dailyUsage", payload.get("daily_usage", []))
    rows = normalize_daily_usage_rows(raw)
    return rows[-limit:]


def daily_usage_for_chart(
    daily_usage: Iterable[Mapping[str, Any]],
    limit: int = 90,
) -> list[dict[str, Any]]:
    """Return compact ascending daily rows for chart attributes."""
    rows = [
        {
            "date": row.get("date"),
            "gas_usage_m3": row.get("gas_usage_m3"),
            "unit_price_cny_per_m3": row.get("unit_price_cny_per_m3"),
        }
        for row in daily_usage
        if isinstance(row, Mapping) and row.get("date")
    ]
    rows.sort(key=lambda row: str(row["date"]))
    return rows[-limit:]


def history_bills_for_chart(
    bills: Iterable[Mapping[str, Any]],
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Return compact history rows compatible with the Hangzhou chart format."""
    rows: list[dict[str, Any]] = []
    for bill in bills:
        if not isinstance(bill, Mapping):
            continue
        fee_type = bill.get("fee_type")
        fee_type_name = bill.get("fee_type_name")
        if not fee_type_name:
            fee_type_name = {
                "G": "燃气费",
                "B": "营业费",
                "L": "违约金",
            }.get(fee_type, fee_type)
        row = {
            "yrMonth": bill.get("billing_month"),
            "currReading": bill.get("current_reading_m3"),
            "lastReading": bill.get("previous_reading_m3"),
            "amount": bill.get("gas_usage_m3"),
            "chrgSum": bill.get("amount"),
            "lastRecordDate": bill.get("previous_reading_date"),
            "currRecordDate": bill.get("current_reading_date"),
            "feetype": fee_type_name,
            "state": bill.get("status_code") or bill.get("status"),
            "stateName": bill.get("status"),
        }
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def select_current_price_step(
    price_data: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Select the tier matching the account's accumulated gas purchase amount."""
    if not isinstance(price_data, Mapping):
        return None
    raw_steps = price_data.get("stepList")
    if not isinstance(raw_steps, list):
        return None
    steps = [dict(step) for step in raw_steps if isinstance(step, Mapping)]
    if not steps:
        return None

    buy_amount = as_number(
        _pick(price_data, "buyamount", "buyAmount", "buy_amount") or 0,
        2,
    )
    if buy_amount is None:
        buy_amount = 0.0
    for step in steps:
        max_amount = as_number(
            _pick(step, "maxMount", "maxAmount", "max_mount"),
            2,
        )
        if max_amount is None or max_amount < 0 or buy_amount <= max_amount:
            return step
    return steps[-1]


def normalize_gas_price(price_data: Mapping[str, Any] | None) -> dict[str, Any]:
    """Normalize the current tiered gas price response."""
    if not isinstance(price_data, Mapping):
        return {}
    normalized = dict(price_data)
    raw_steps = price_data.get("stepList")
    steps: list[dict[str, Any]] = []
    if isinstance(raw_steps, list):
        for raw_step in raw_steps:
            if not isinstance(raw_step, Mapping):
                continue
            step = dict(raw_step)
            price = as_number(_pick(step, "price", "unitPrice"), 4)
            if price is not None:
                step["price"] = price
            max_amount = as_number(
                _pick(step, "maxMount", "maxAmount", "max_mount"),
                2,
            )
            if max_amount is not None:
                step["maxMount"] = max_amount
            steps.append(step)
    if steps:
        normalized["stepList"] = steps
    buy_amount = as_number(
        _pick(price_data, "buyamount", "buyAmount", "buy_amount"),
        2,
    )
    if buy_amount is not None:
        normalized["buyamount"] = buy_amount

    current_step = select_current_price_step(normalized)
    if current_step is not None:
        normalized["currentStep"] = current_step
        normalized["currentStepName"] = _pick(current_step, "stepName", "name", "title")
        normalized["currentPrice"] = as_number(
            _pick(current_step, "price", "unitPrice"),
            4,
        )
    return normalized


def _normalize_meter_reading(
    datas: Mapping[str, Any],
    bills: Iterable[Mapping[str, Any]],
) -> tuple[float | None, str | None, str | None]:
    """Return cumulative meter reading, reading date, and meter number."""
    readings = datas.get("readingRptList")
    if isinstance(readings, list):
        for item in readings:
            if not isinstance(item, Mapping):
                continue
            reading = as_amount(
                _pick(item, "currReading", "currentReading", "current_reading")
            )
            if reading is not None:
                return (
                    reading,
                    _pick(item, "recordDate", "readingDate", "currRecordDate"),
                    _pick(item, "resId", "resCode", "meterNo"),
                )

    gas_fee = datas.get("gasFee")
    if isinstance(gas_fee, Mapping):
        reading = as_amount(
            _pick(gas_fee, "currReading", "currentReading", "current_reading")
        )
        if reading is not None:
            return (
                reading,
                _pick(gas_fee, "recordDate", "readingDate", "currRecordDate"),
                _pick(gas_fee, "resId", "resCode", "meterNo"),
            )

    for bill in bills:
        reading = bill.get("current_reading_m3")
        if isinstance(reading, (int, float)):
            return (
                float(reading),
                bill.get("current_reading_date"),
                bill.get("meter_number"),
            )
    return None, None, None


def _sum_unpaid_entries(
    parent: Any,
    list_key: str,
) -> float | None:
    """Sum explicit unpaid amounts from preCheck fee rows."""
    if not isinstance(parent, Mapping):
        return None
    fees = parent.get(list_key)
    if not isinstance(fees, list):
        return None
    found = False
    total = 0.0
    for fee in fees:
        if not isinstance(fee, Mapping):
            continue
        value = as_amount(_pick(fee, "totalUnpaidFee", "unpaidFee", "unpaidAmount"))
        if value is None:
            continue
        found = True
        total += max(value, 0.0)
    return round(total, 2) if found else None


def _normalize_arrears(datas: Mapping[str, Any]) -> float:
    """Calculate total outstanding gas and business fees in yuan."""
    gas_total = as_amount(
        _pick(datas, "totalGasFee", "totalUnpaidGasFee", "gasUnpaidFee")
    )
    biz_total = as_amount(
        _pick(datas, "totalBizFee", "totalUnpaidBizFee", "bizUnpaidFee")
    )
    if gas_total is not None or biz_total is not None:
        return round(
            max(gas_total or 0.0, 0.0) + max(biz_total or 0.0, 0.0),
            2,
        )

    explicit = as_amount(_pick(datas, "totalFee", "totalUnpaidFee", "fee", "arrears"))
    if explicit is not None:
        return round(max(explicit, 0.0), 2)

    gas_unpaid = _sum_unpaid_entries(datas.get("gasFee"), "gasFeeList")
    biz_unpaid = _sum_unpaid_entries(datas.get("bizFee"), "bizFeeList")
    if gas_unpaid is not None or biz_unpaid is not None:
        return round((gas_unpaid or 0.0) + (biz_unpaid or 0.0), 2)
    return 0.0


def _normalize_fee_types(
    datas: Mapping[str, Any],
    bills: Iterable[Mapping[str, Any]],
) -> tuple[str, ...]:
    """Return fee categories present in the current account response."""
    types: list[str] = []

    def _has_fee_rows(parent: Any, list_key: str) -> bool:
        if not isinstance(parent, Mapping):
            return False
        rows = parent.get(list_key)
        return isinstance(rows, list) and bool(rows)

    if (as_amount(datas.get("totalGasFee")) or 0.0) > 0 or _has_fee_rows(
        datas.get("gasFee"), "gasFeeList"
    ):
        types.append("G")
    if (as_amount(datas.get("totalBizFee")) or 0.0) > 0 or _has_fee_rows(
        datas.get("bizFee"), "bizFeeList"
    ):
        types.append("B")
    for bill in bills:
        fee_type = bill.get("fee_type")
        if fee_type and fee_type not in types:
            types.append(str(fee_type))
    return tuple(types)


@dataclass(frozen=True, slots=True)
class TowngasSnapshot:
    """Normalized data collected from the Towngas WeChat H5 portal."""

    account_name: str
    org_code: str
    subs_code: str
    balance: float | None
    arrears: float
    fee_types: tuple[str, ...] = ()
    bills: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    meter_reading: float | None = None
    meter_reading_date: str | None = None
    meter_number: str | None = None
    current_gas_price: float | None = None
    gas_price: dict[str, Any] = field(default_factory=dict)
    daily_usage: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    @property
    def latest_bill(self) -> dict[str, Any] | None:
        return self.bills[0] if self.bills else None

    @property
    def gas_bills(self) -> tuple[dict[str, Any], ...]:
        """Return bills that contain gas usage."""
        return tuple(bill for bill in self.bills if _is_gas_bill(bill))

    @property
    def latest_gas_bill(self) -> dict[str, Any] | None:
        """Return the most recent bill that contains gas usage."""
        return self.gas_bills[0] if self.gas_bills else None

    @property
    def latest_daily_usage(self) -> dict[str, Any] | None:
        """Return the most recent persisted daily usage record."""
        return self.daily_usage[-1] if self.daily_usage else None


def normalize_h5_snapshot(
    *,
    account_name: str,
    org_code: str,
    subs_code: str,
    account_data: Mapping[str, Any],
    history_data: Mapping[str, Any] | None = None,
    history_limit: int = 12,
    gas_price_data: Mapping[str, Any] | None = None,
    fallback_bills: Iterable[Mapping[str, Any]] = (),
    fallback_gas_price: Mapping[str, Any] | None = None,
    daily_usage: Iterable[Mapping[str, Any]] = (),
) -> TowngasSnapshot:
    """Combine preCheck, history, and gas price responses into one snapshot."""
    datas = account_data.get("datas")
    if not isinstance(datas, Mapping):
        datas = {}

    if history_data is None and fallback_bills:
        bills = tuple(dict(bill) for bill in fallback_bills)
    else:
        bills = normalize_h5_bills(
            account_data=account_data,
            history_data=history_data or {},
            limit=history_limit,
        )

    price = (
        normalize_gas_price(gas_price_data)
        if gas_price_data is not None
        else dict(fallback_gas_price or {})
    )
    meter_reading, meter_reading_date, meter_number = _normalize_meter_reading(
        datas,
        bills,
    )
    return TowngasSnapshot(
        account_name=account_name,
        org_code=org_code,
        subs_code=str(_pick(datas, "subsCode", "subs_code") or subs_code),
        balance=as_amount(_pick(datas, "savingSum", "balance", "presaving")),
        arrears=_normalize_arrears(datas),
        fee_types=_normalize_fee_types(datas, bills),
        bills=bills,
        meter_reading=meter_reading,
        meter_reading_date=(
            str(meter_reading_date) if meter_reading_date not in (None, "") else None
        ),
        meter_number=(str(meter_number) if meter_number not in (None, "") else None),
        current_gas_price=as_number(price.get("currentPrice"), 4),
        gas_price=price,
        daily_usage=tuple(dict(row) for row in daily_usage),
    )


@dataclass(frozen=True, slots=True)
class TowngasAccountConfig:
    """Configuration for one gas customer account under a WeChat H5 login."""

    org_id: str
    org_code: str
    subs_id: str
    subs_code: str
    account_name: str = ""

    @property
    def key(self) -> str:
        """Return the stable unique key for this gas account."""
        return f"{self.org_code}_{self.subs_code}"

    @property
    def display_name(self) -> str:
        """Return a friendly label for UI and device naming."""
        return self.account_name or self.subs_code

    @property
    def org_name(self) -> str:
        """Return the branch company display name."""
        return _get_org_name(self.org_code)

    def as_dict(self) -> dict[str, str]:
        """Serialize to a config-entry safe dictionary."""
        return {
            _CONF_ORG_ID: self.org_id,
            _CONF_ORG_CODE: self.org_code,
            _CONF_SUBS_ID: self.subs_id,
            _CONF_SUBS_CODE: self.subs_code,
            _CONF_ACCOUNT_NAME: self.account_name,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> TowngasAccountConfig:
        """Deserialize from a config entry mapping."""
        return cls(
            org_id=str(data.get(_CONF_ORG_ID, "")).strip(),
            org_code=_normalize_org_code(str(data.get(_CONF_ORG_CODE, ""))),
            subs_id=str(data.get(_CONF_SUBS_ID, "")).strip(),
            subs_code=str(data.get(_CONF_SUBS_CODE, "")).strip(),
            account_name=str(data.get(_CONF_ACCOUNT_NAME, "")).strip(),
        )


def build_entry_title(
    accounts: _Sequence[TowngasAccountConfig],
    default_name: str,
) -> str:
    """Build a descriptive config entry title from linked accounts."""
    if not accounts:
        return default_name
    if len(accounts) == 1:
        return f"{default_name} {accounts[0].display_name}"
    return f"{default_name} {accounts[0].display_name} 等{len(accounts)}个户号"


def cached_bills_by_account_from_store(
    payload: Any,
    fallback_account_key: str | None = None,
) -> dict[str, tuple[dict[str, Any], ...]]:
    """Load per-account bill caches while remaining compatible with v2 flat stores."""
    if not isinstance(payload, Mapping):
        return {}
    raw_accounts = payload.get("accounts")
    if isinstance(raw_accounts, Mapping):
        return {
            str(key): cached_bills_from_store(value)
            for key, value in raw_accounts.items()
        }
    if fallback_account_key and "bills" in payload:
        return {fallback_account_key: cached_bills_from_store(payload)}
    return {}


def daily_usage_by_account_from_store(
    payload: Any,
    *,
    limit: int = 365,
    fallback_account_key: str | None = None,
) -> dict[str, tuple[dict[str, Any], ...]]:
    """Load per-account daily usage caches while supporting v2 flat stores."""
    if not isinstance(payload, Mapping):
        return {}
    raw_accounts = payload.get("accounts")
    if isinstance(raw_accounts, Mapping):
        return {
            str(key): daily_usage_from_store(value, limit=limit)
            for key, value in raw_accounts.items()
        }
    if fallback_account_key and (
        "dailyUsage" in payload or "daily_usage" in payload
    ):
        return {
            fallback_account_key: daily_usage_from_store(payload, limit=limit)
        }
    return {}
