"""Tests for the Towngas CST maintenance window."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "towngas"
    / "maintenance.py"
)
SPEC = importlib.util.spec_from_file_location(
    "towngas_maintenance",
    MODULE_PATH,
)
assert SPEC and SPEC.loader
MAINTENANCE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MAINTENANCE
SPEC.loader.exec_module(MAINTENANCE)

is_maintenance_window = MAINTENANCE.is_maintenance_window
should_skip_data_request = MAINTENANCE.should_skip_data_request
CST = MAINTENANCE.CST


class MaintenanceWindowTests(unittest.TestCase):
    def test_window_boundaries(self) -> None:
        self.assertFalse(
            is_maintenance_window(datetime(2026, 12, 15, 23, 29, 59, tzinfo=CST))
        )
        self.assertTrue(
            is_maintenance_window(datetime(2026, 12, 15, 23, 30, tzinfo=CST))
        )
        self.assertTrue(
            is_maintenance_window(datetime(2026, 12, 15, 23, 59, 59, tzinfo=CST))
        )
        self.assertTrue(is_maintenance_window(datetime(2026, 12, 16, 0, 0, tzinfo=CST)))
        self.assertTrue(
            is_maintenance_window(datetime(2026, 12, 16, 0, 29, 59, tzinfo=CST))
        )
        self.assertFalse(
            is_maintenance_window(datetime(2026, 12, 16, 0, 30, tzinfo=CST))
        )

    def test_utc_input_is_converted_to_cst(self) -> None:
        self.assertTrue(
            is_maintenance_window(datetime(2026, 12, 15, 15, 30, tzinfo=UTC))
        )
        self.assertTrue(
            is_maintenance_window(datetime(2026, 12, 15, 16, 29, tzinfo=UTC))
        )
        self.assertFalse(
            is_maintenance_window(datetime(2026, 12, 15, 16, 30, tzinfo=UTC))
        )

    def test_first_refresh_without_previous_data_is_not_skipped(self) -> None:
        during_window = datetime(2026, 12, 15, 23, 45, tzinfo=CST)
        self.assertTrue(
            should_skip_data_request(
                during_window,
                has_previous_data=True,
            )
        )
        self.assertFalse(
            should_skip_data_request(
                during_window,
                has_previous_data=False,
            )
        )


if __name__ == "__main__":
    unittest.main()
