"""Sensors for the Towngas integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import TowngasConfigEntry
from .const import DAILY_USAGE_ATTRIBUTE_LIMIT, DOMAIN, NAME
from .coordinator import TowngasCoordinator
from .model import (
    GasUsageTotals,
    TowngasSnapshot,
    calculate_gas_totals,
    daily_usage_for_chart,
    format_gas_usage_summary,
    history_bills_for_chart,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class TowngasSensorDescription(SensorEntityDescription):
    """Describe a Towngas sensor."""

    value_fn: Callable[[TowngasSnapshot], float | str | None]
    attributes_fn: Callable[[TowngasSnapshot], dict[str, Any]]


def _gas_totals(data: TowngasSnapshot) -> GasUsageTotals:
    """Return current rolling and calendar-year gas totals."""
    return calculate_gas_totals(data.bills, dt_util.now().year)


def _totals_attributes(
    data: TowngasSnapshot,
    totals: GasUsageTotals,
    *,
    current_year_only: bool,
) -> dict[str, Any]:
    """Return common attributes for a gas totals sensor."""
    bills = totals.current_year_bills if current_year_only else totals.bills
    return {
        "account_number": data.subs_code,
        "organisation_code": data.org_code,
        "basis": (
            "current_year_within_latest_6_gas_bills"
            if current_year_only
            else "latest_6_gas_bills"
        ),
        "period_count": len(bills),
        "billing_months": [bill.get("billing_month") for bill in bills],
        "year": totals.current_year if current_year_only else None,
    }


def _meter_reading_attributes(data: TowngasSnapshot) -> dict[str, Any]:
    """Return meter metadata and chart-ready recent bill history."""
    return {
        "account_number": data.subs_code,
        "organisation_code": data.org_code,
        "meter_number": data.meter_number,
        "reading_date": data.meter_reading_date,
        "historyBills": history_bills_for_chart(data.bills, limit=12),
    }


def _current_gas_price_attributes(data: TowngasSnapshot) -> dict[str, Any]:
    """Return the raw tiers and selected current tier for the price sensor."""
    price = data.gas_price
    current_step = price.get("currentStep")
    return {
        "account_number": data.subs_code,
        "organisation_code": data.org_code,
        "stepName": price.get("currentStepName")
        or (current_step.get("stepName") if isinstance(current_step, dict) else None),
        "buyamount": price.get("buyamount"),
        "stepList": price.get("stepList", []),
        "currentStep": current_step,
    }


def _daily_usage_attributes(data: TowngasSnapshot) -> dict[str, Any]:
    """Return the latest daily reading and a compact chart window."""
    latest = data.latest_daily_usage or {}
    history = daily_usage_for_chart(
        data.daily_usage,
        limit=DAILY_USAGE_ATTRIBUTE_LIMIT,
    )
    return {
        "account_number": data.subs_code,
        "organisation_code": data.org_code,
        "date": latest.get("date"),
        "unit_price_cny_per_m3": latest.get("unit_price_cny_per_m3"),
        "begin_reading_m3": latest.get("begin_reading_m3"),
        "end_reading_m3": latest.get("end_reading_m3"),
        "historyDailyUsage": history,
        "history_days": len(history),
        "history_start_date": history[0]["date"] if history else None,
        "history_end_date": history[-1]["date"] if history else None,
    }


SENSORS: tuple[TowngasSensorDescription, ...] = (
    TowngasSensorDescription(
        key="account_balance",
        translation_key="account_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.balance,
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "arrears": data.arrears,
            "fee_types": list(data.fee_types),
        },
    ),
    TowngasSensorDescription(
        key="arrears",
        translation_key="arrears",
        icon="mdi:cash-clock",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.arrears,
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "has_arrears": data.arrears > 0,
            "balance": data.balance,
            "fee_types": list(data.fee_types),
        },
    ),
    TowngasSensorDescription(
        key="latest_bill",
        translation_key="latest_bill",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_bill.get("amount") if data.latest_bill else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "latest_bill": data.latest_bill,
            "history": list(data.bills),
        },
    ),
    TowngasSensorDescription(
        key="bill_history",
        translation_key="bill_history",
        value_fn=lambda data: format_gas_usage_summary(data.bills),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "summary": format_gas_usage_summary(data.bills),
            "bill_count": len(data.gas_bills),
            "latest_billing_month": (
                data.latest_gas_bill.get("billing_month")
                if data.latest_gas_bill
                else None
            ),
            "latest_bill": data.latest_bill,
            "bills": list(data.bills),
        },
    ),
    TowngasSensorDescription(
        key="gas_meter_reading",
        translation_key="gas_meter_reading",
        icon="mdi:meter-gas",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value_fn=lambda data: data.meter_reading,
        attributes_fn=_meter_reading_attributes,
    ),
    TowngasSensorDescription(
        key="current_gas_price",
        translation_key="current_gas_price",
        icon="mdi:currency-cny",
        native_unit_of_measurement="CNY/m³",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value_fn=lambda data: data.current_gas_price,
        attributes_fn=_current_gas_price_attributes,
    ),
    TowngasSensorDescription(
        key="daily_gas_usage",
        translation_key="daily_gas_usage",
        icon="mdi:chart-bar",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_daily_usage.get("gas_usage_m3")
            if data.latest_daily_usage
            else None
        ),
        attributes_fn=_daily_usage_attributes,
    ),
    TowngasSensorDescription(
        key="previous_gas_usage",
        translation_key="previous_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_gas_bill.get("gas_usage_m3") if data.latest_gas_bill else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "current_reading_m3": data.latest_gas_bill.get("current_reading_m3")
            if data.latest_gas_bill
            else None,
            "previous_reading_m3": data.latest_gas_bill.get("previous_reading_m3")
            if data.latest_gas_bill
            else None,
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_cost",
        translation_key="previous_gas_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_gas_bill.get("amount") if data.latest_gas_bill else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "unpaid_amount": data.latest_gas_bill.get("unpaid_amount")
            if data.latest_gas_bill
            else None,
            "late_fee": data.latest_gas_bill.get("late_fee")
            if data.latest_gas_bill
            else None,
            "balance_deduction": data.latest_gas_bill.get("balance_deduction")
            if data.latest_gas_bill
            else None,
            "status": data.latest_gas_bill.get("status")
            if data.latest_gas_bill
            else None,
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_unit_price",
        translation_key="previous_gas_unit_price",
        native_unit_of_measurement="CNY/m³",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value_fn=lambda data: (
            data.latest_gas_bill.get("unit_price_cny_per_m3")
            if data.latest_gas_bill
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": data.latest_gas_bill.get("billing_month")
            if data.latest_gas_bill
            else None,
            "tariff_tiers": data.latest_gas_bill.get("tariff_tiers", [])
            if data.latest_gas_bill
            else [],
            "weighted_average_price_cny_per_m3": (
                data.latest_gas_bill.get("weighted_average_price_cny_per_m3")
                if data.latest_gas_bill
                else None
            ),
            "price_method": data.latest_gas_bill.get("unit_price_source")
            if data.latest_gas_bill
            else None,
        },
    ),
    TowngasSensorDescription(
        key="recent_year_gas_usage",
        translation_key="recent_year_gas_usage",
        icon="mdi:gas-cylinder",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: _gas_totals(data).usage_m3,
        attributes_fn=lambda data: _totals_attributes(
            data,
            _gas_totals(data),
            current_year_only=False,
        ),
    ),
    TowngasSensorDescription(
        key="recent_year_gas_cost",
        translation_key="recent_year_gas_cost",
        icon="mdi:cash-multiple",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: _gas_totals(data).cost,
        attributes_fn=lambda data: _totals_attributes(
            data,
            _gas_totals(data),
            current_year_only=False,
        ),
    ),
    TowngasSensorDescription(
        key="current_year_gas_usage",
        translation_key="current_year_gas_usage",
        icon="mdi:calendar-range",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: _gas_totals(data).current_year_usage_m3,
        attributes_fn=lambda data: _totals_attributes(
            data,
            _gas_totals(data),
            current_year_only=True,
        ),
    ),
    TowngasSensorDescription(
        key="current_year_gas_cost",
        translation_key="current_year_gas_cost",
        icon="mdi:cash-multiple",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: _gas_totals(data).current_year_cost,
        attributes_fn=lambda data: _totals_attributes(
            data,
            _gas_totals(data),
            current_year_only=True,
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Towngas sensors."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        TowngasSensor(coordinator, entry, description) for description in SENSORS
    )


class TowngasSensor(CoordinatorEntity[TowngasCoordinator], SensorEntity):
    """Representation of a Towngas portal value."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: TowngasSensorDescription

    def __init__(
        self,
        coordinator: TowngasCoordinator,
        entry: TowngasConfigEntry,
        description: TowngasSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        account_name = coordinator.data.account_name or NAME
        self._attr_unique_id = (
            f"{entry.data['org_code']}_{entry.data['subs_code']}_{description.key}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    f"{entry.data['org_code']}_{entry.data['subs_code']}",
                )
            },
            manufacturer="Towngas",
            model="微信网上营业厅",
            name=f"{NAME} {account_name}",
            serial_number=entry.data["subs_code"],
        )

    @property
    def native_value(self) -> float | str | None:
        """Return the current sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return normalized account and bill details."""
        return self.entity_description.attributes_fn(self.coordinator.data)
