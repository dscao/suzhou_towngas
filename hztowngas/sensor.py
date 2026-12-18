"""Sensor platform for TownGas Meter — exposes currReading as m³."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util

from .const import CONF_SUBS_CODE, CONF_SUBS_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor from a config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: DataUpdateCoordinator = data["coordinator"]
    schedule_info: dict = data["schedule_info"]
    subs_id = entry.data[CONF_SUBS_ID]
    subs_code = entry.data.get(CONF_SUBS_CODE, subs_id[:8])

    async_add_entities(
        [
            TownGasMeterSensor(coordinator, entry, subs_id, subs_code, schedule_info),
            TownGasPriceSensor(coordinator, subs_id, subs_code),
        ],
        True,
    )


def _history_bills(groups: Any) -> list[dict[str, Any]]:
    """Flatten the latest 12 bills."""
    bills: list[dict[str, Any]] = []
    if not isinstance(groups, list):
        return bills
    for group in groups:
        if not isinstance(group, dict):
            continue
        fee_list = group.get("gasFeeList")
        if not isinstance(fee_list, list):
            continue
        for bill in fee_list:
            if not isinstance(bill, dict):
                continue
            bills.append(
                {
                    "yrMonth": bill.get("yrMonth") or group.get("yrMonth"),
                    "currReading": bill.get("currReading"),
                    "amount": bill.get("amount"),
                    "chrgSum": bill.get("chrgSum"),
                    "lastReading": bill.get("lastReading"),
                    "lastRecordDate": bill.get("lastRecordDate") or group.get("lastRecordDate"),
                    "feetype": bill.get("feetype"),
                    "state": bill.get("state"),
                }
            )
            if len(bills) == 12:
                return bills
    return bills


class TownGasMeterSensor(CoordinatorEntity, SensorEntity):
    """Gas meter total reading in m³."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.GAS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_icon = "mdi:meter-gas"
    _attr_suggested_display_precision = 0

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        entry: ConfigEntry,
        subs_id: str,
        subs_code: str,
        schedule_info: dict,
    ) -> None:
        super().__init__(coordinator)
        self._subs_id = subs_id
        self._subs_code = subs_code
        self._schedule_info = schedule_info
        self._attr_unique_id = f"towngas_{subs_id}_reading"
        self._attr_translation_key = "gas_meter_reading"

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, self._subs_id)},
            "name": f"港华燃气表 {self._subs_code}",
            "manufacturer": "港华燃气",
            "model": "NB-IoT 燃气表",
        }

    def _get_curr_reading(self) -> str | None:
        """从 readingRptList[0].currReading 读取，月初 fallback 到 gasFee.currReading."""
        datas = (self.coordinator.data or {}).get("datas")
        if not isinstance(datas, dict):
            return None
        lst = datas.get("readingRptList")
        if lst and isinstance(lst, list):
            first = lst[0]
            if isinstance(first, dict) and first.get("currReading") is not None:
                return first.get("currReading")
        gas_fee = datas.get("gasFee")
        if isinstance(gas_fee, dict):
            return gas_fee.get("currReading")
        return None

    @property
    def native_value(self) -> float | None:
        raw = self._get_curr_reading()
        if raw is None:
            return None
        try:
            return float(raw)
        except (ValueError, TypeError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        datas = (self.coordinator.data or {}).get("datas", {})
        if not isinstance(datas, dict):
            return {}
        attrs: dict[str, Any] = {}
        for key in (
            "subsCode", "subsName", "subsAddr", "chargeType",
            "totalFee", "errorCode", "errorMsg", "savingSum",
        ):
            val = datas.get(key)
            if val is not None:
                attrs[key] = val
        lst = datas.get("readingRptList")
        if lst and isinstance(lst, list) and lst:
            rpt = lst[0]
            if isinstance(rpt, dict):
                for k in ("recordDate", "resId", "amount"):
                    if rpt.get(k) is not None:
                        attrs[k] = rpt[k]
        gas_fee = datas.get("gasFee")
        if isinstance(gas_fee, dict):
            for k in ("lastReading", "totalAmount", "totalFee", "recordDate",
                      "orgShortName", "orgCode"):
                if gas_fee.get(k) is not None:
                    attrs.setdefault(k, gas_fee[k])
            fee_list = gas_fee.get("gasFeeList")
            if fee_list and isinstance(fee_list, list) and isinstance(fee_list[0], dict):
                bill = fee_list[0]
                for k in ("yrMonth", "amount", "price", "chrgSum", "unpaidFee",
                          "paidSum", "lateFeeDate", "lastReading", "currReading"):
                    if bill.get(k) is not None:
                        attrs.setdefault(f"bill_{k}", bill[k])

        attrs["historyBills"] = _history_bills(
            (self.coordinator.data or {}).get("historyBillGroups")
        )

        now = dt_util.utcnow()
        for key in ("next_data_refresh", "next_token_refresh"):
            ts = self._schedule_info.get(key)
            if ts is not None:
                delta = int((ts - now).total_seconds())
                attrs[key] = ts.isoformat()
                attrs[f"{key}_in"] = f"{max(delta, 0)}s"

        return attrs


def _current_price_step(data: Any) -> dict[str, Any] | None:
    """Select the price tier matching the accumulated gas purchase amount."""
    if not isinstance(data, dict) or not isinstance(data.get("stepList"), list):
        return None
    steps = [step for step in data["stepList"] if isinstance(step, dict)]
    if not steps:
        return None
    try:
        buy_amount = float(data.get("buyamount") or 0)
    except (ValueError, TypeError):
        buy_amount = 0
    for step in steps:
        try:
            max_amount = float(step.get("maxMount", -1))
        except (ValueError, TypeError):
            max_amount = -1
        if max_amount < 0 or buy_amount <= max_amount:
            return step
    return steps[-1]


class TownGasPriceSensor(CoordinatorEntity, SensorEntity):
    """Current gas price in CNY per cubic meter."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = "元/m³"
    _attr_icon = "mdi:currency-cny"
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        subs_id: str,
        subs_code: str,
    ) -> None:
        super().__init__(coordinator)
        self._subs_id = subs_id
        self._subs_code = subs_code
        self._attr_unique_id = f"towngas_{subs_id}_current_price"
        self._attr_translation_key = "current_gas_price"

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, self._subs_id)},
            "name": f"港华燃气表 {self._subs_code}",
            "manufacturer": "港华燃气",
            "model": "NB-IoT 燃气表",
        }

    @property
    def native_value(self) -> float | None:
        step = _current_price_step((self.coordinator.data or {}).get("gasPrice"))
        if step is None:
            return None
        try:
            return float(step["price"])
        except (KeyError, ValueError, TypeError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = (self.coordinator.data or {}).get("gasPrice")
        step = _current_price_step(data)
        if not isinstance(data, dict) or step is None:
            return {}
        return {
            "stepName": step.get("stepName"),
            "buyamount": data.get("buyamount"),
            "stepList": data.get("stepList"),
        }
