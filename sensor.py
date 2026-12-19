"""Sensors for the Towngas WeChat H5 integration (multi-account)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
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

from . import TowngasConfigEntry
from .const import DAILY_USAGE_ATTRIBUTE_LIMIT, DOMAIN, NAME
from .coordinator import TowngasCoordinator
from .maintenance import CST
from .model import (
    TowngasAccountConfig,
    TowngasSnapshot,
    calculate_gas_totals,
    daily_usage_for_chart,
    format_gas_usage_summary,
    history_bills_for_chart,
)

PARALLEL_UPDATES = 0


def _current_year() -> int:
    return datetime.now(CST).year


@dataclass(frozen=True, kw_only=True)
class TowngasSensorDescription(SensorEntityDescription):
    """Describe a Towngas sensor."""

    value_fn: Callable[[TowngasSnapshot], float | str | None]
    attributes_fn: Callable[[TowngasSnapshot], dict[str, Any]]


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
            "chart_history": history_bills_for_chart(data.bills),
        },
    ),
    TowngasSensorDescription(
        key="gas_meter_reading",
        translation_key="gas_meter_reading",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value_fn=lambda data: data.meter_reading,
        attributes_fn=lambda data: {
            key: value
            for key, value in {
                "account_number": data.subs_code,
                "organisation_code": data.org_code,
                "meter_number": data.meter_number,
                "reading_date": data.meter_reading_date,
            }.items()
            if value not in (None, "")
        },
    ),
    TowngasSensorDescription(
        key="current_gas_price",
        translation_key="current_gas_price",
        native_unit_of_measurement="CNY/m³",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value_fn=lambda data: data.current_gas_price,
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "current_step_name": data.gas_price.get("currentStepName"),
            "buy_amount": data.gas_price.get("buyamount"),
            "steps": data.gas_price.get("stepList", []),
        },
    ),
    TowngasSensorDescription(
        key="daily_gas_usage",
        translation_key="daily_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_daily_usage.get("gas_usage_m3")
            if data.latest_daily_usage
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "latest_date": (
                data.latest_daily_usage.get("date")
                if data.latest_daily_usage
                else None
            ),
            "daily_usage": daily_usage_for_chart(
                data.daily_usage,
                limit=DAILY_USAGE_ATTRIBUTE_LIMIT,
            ),
        },
    ),
    TowngasSensorDescription(
        key="previous_gas_usage",
        translation_key="previous_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            data.latest_gas_bill.get("gas_usage_m3")
            if data.latest_gas_bill
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "billing_month": (
                data.latest_gas_bill.get("billing_month")
                if data.latest_gas_bill
                else None
            ),
            "current_reading_m3": (
                data.latest_gas_bill.get("current_reading_m3")
                if data.latest_gas_bill
                else None
            ),
            "previous_reading_m3": (
                data.latest_gas_bill.get("previous_reading_m3")
                if data.latest_gas_bill
                else None
            ),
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
            "billing_month": (
                data.latest_gas_bill.get("billing_month")
                if data.latest_gas_bill
                else None
            ),
            "unpaid_amount": (
                data.latest_gas_bill.get("unpaid_amount")
                if data.latest_gas_bill
                else None
            ),
            "late_fee": (
                data.latest_gas_bill.get("late_fee")
                if data.latest_gas_bill
                else None
            ),
            "balance_deduction": (
                data.latest_gas_bill.get("balance_deduction")
                if data.latest_gas_bill
                else None
            ),
            "status": (
                data.latest_gas_bill.get("status")
                if data.latest_gas_bill
                else None
            ),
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
            "billing_month": (
                data.latest_gas_bill.get("billing_month")
                if data.latest_gas_bill
                else None
            ),
            "tariff_tiers": (
                data.latest_gas_bill.get("tariff_tiers", [])
                if data.latest_gas_bill
                else []
            ),
            "weighted_average_price_cny_per_m3": (
                data.latest_gas_bill.get("weighted_average_price_cny_per_m3")
                if data.latest_gas_bill
                else None
            ),
            "price_method": (
                data.latest_gas_bill.get("unit_price_source")
                if data.latest_gas_bill
                else None
            ),
        },
    ),
    TowngasSensorDescription(
        key="recent_year_gas_usage",
        translation_key="recent_year_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            calculate_gas_totals(data.bills, _current_year()).usage_m3
            if data.gas_bills
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "bill_count": len(
                calculate_gas_totals(data.bills, _current_year()).bills
            ),
        },
    ),
    TowngasSensorDescription(
        key="recent_year_gas_cost",
        translation_key="recent_year_gas_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            calculate_gas_totals(data.bills, _current_year()).cost
            if data.gas_bills
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "bill_count": len(
                calculate_gas_totals(data.bills, _current_year()).bills
            ),
        },
    ),
    TowngasSensorDescription(
        key="current_year_gas_usage",
        translation_key="current_year_gas_usage",
        device_class=SensorDeviceClass.GAS,
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            calculate_gas_totals(data.bills, _current_year()).current_year_usage_m3
            if data.gas_bills
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "year": _current_year(),
            "bill_count": len(
                calculate_gas_totals(
                    data.bills, _current_year()
                ).current_year_bills
            ),
        },
    ),
    TowngasSensorDescription(
        key="current_year_gas_cost",
        translation_key="current_year_gas_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="CNY",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: (
            calculate_gas_totals(data.bills, _current_year()).current_year_cost
            if data.gas_bills
            else None
        ),
        attributes_fn=lambda data: {
            "account_number": data.subs_code,
            "organisation_code": data.org_code,
            "year": _current_year(),
            "bill_count": len(
                calculate_gas_totals(
                    data.bills, _current_year()
                ).current_year_bills
            ),
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TowngasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Towngas sensors for all linked gas accounts."""
    coordinator = entry.runtime_data.coordinator
    accounts = entry.runtime_data.accounts
    async_add_entities(
        TowngasSensor(coordinator, account, description)
        for account in accounts
        for description in SENSORS
    )


class TowngasSensor(CoordinatorEntity[TowngasCoordinator], SensorEntity):
    """Representation of a Towngas WeChat H5 sensor for one gas account."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: TowngasSensorDescription

    def __init__(
        self,
        coordinator: TowngasCoordinator,
        account: TowngasAccountConfig,
        description: TowngasSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._account_key = account.key
        self._org_name = account.org_name
        self._attr_unique_id = f"{account.key}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, account.key)},
            manufacturer="Towngas",
            model=account.org_name,
            name=f"{NAME} {account.display_name}",
            serial_number=account.subs_code,
        )

    @property
    def _snapshot(self) -> TowngasSnapshot | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._account_key)

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return super().available and self._snapshot is not None

    @property
    def native_value(self) -> float | str | None:
        """Return the current sensor value."""
        snapshot = self._snapshot
        if snapshot is None:
            return None
        return self.entity_description.value_fn(snapshot)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return normalized account and bill details."""
        snapshot = self._snapshot
        if snapshot is None:
            return {}
        return {
            "sensor_key": self.entity_description.key,
            "organisation_name": self._org_name,
            **self.entity_description.attributes_fn(snapshot),
        }
