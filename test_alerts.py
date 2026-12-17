"""Tests for the alert rules and for loading settings. Run: py -m unittest -v"""

import json
import os
import tempfile
import unittest
from unittest import mock

import config as config_module
from battery_monitor import BatteryInfo, BatteryMonitor


class FakeConfig:
    def __init__(self, **values):
        self.values = {"enabled": True, "low_threshold": 20, "high_threshold": 90,
                       "low_alert_enabled": True, "high_alert_enabled": True,
                       "battery_name": "Test"}
        self.values.update(values)

    def get(self, key, default=None):
        return self.values.get(key, default)


def make_monitor(**cfg):
    monitor = BatteryMonitor(FakeConfig(**cfg))
    monitor.fired = []
    monitor.on_alert = lambda kind, info: monitor.fired.append(kind)
    return monitor


def reading(percent, plugged):
    return BatteryInfo(percent=percent, power_plugged=plugged, secsleft=600)


class LowAlertTests(unittest.TestCase):
    def test_fires_at_exactly_the_threshold(self):
        m = make_monitor()
        m._check_alerts(reading(20, False))
        self.assertEqual(m.fired, ["LOW"])

    def test_does_not_fire_above_threshold(self):
        m = make_monitor()
        m._check_alerts(reading(21, False))
        self.assertEqual(m.fired, [])

    def test_does_not_fire_while_charging(self):
        m = make_monitor()
        m._check_alerts(reading(10, True))
        self.assertEqual(m.fired, [])

    def test_fires_once_per_cycle(self):
        m = make_monitor()
        for pct in (20, 19, 18):
            m._check_alerts(reading(pct, False))
        self.assertEqual(m.fired, ["LOW"])

    def test_rearms_after_recovering_past_threshold_plus_3(self):
        m = make_monitor()
        m._check_alerts(reading(20, False))
        m._check_alerts(reading(24, False))   # above 20 + 3: re-armed
        m._check_alerts(reading(20, False))
        self.assertEqual(m.fired, ["LOW", "LOW"])

    def test_does_not_rearm_inside_the_hysteresis_band(self):
        m = make_monitor()
        m._check_alerts(reading(20, False))
        m._check_alerts(reading(23, False))   # not above 20 + 3
        m._check_alerts(reading(20, False))
        self.assertEqual(m.fired, ["LOW"])


class HighAlertTests(unittest.TestCase):
    def test_fires_at_exactly_the_threshold_when_plugged_in(self):
        m = make_monitor()
        m._check_alerts(reading(90, True))
        self.assertEqual(m.fired, ["HIGH"])

    def test_does_not_fire_on_battery(self):
        m = make_monitor()
        m._check_alerts(reading(95, False))
        self.assertEqual(m.fired, [])

    def test_fires_once_then_rearms_after_dropping_below_threshold_minus_3(self):
        m = make_monitor()
        m._check_alerts(reading(90, True))
        m._check_alerts(reading(91, True))
        m._check_alerts(reading(86, False))   # below 90 - 3: re-armed
        m._check_alerts(reading(90, True))
        self.assertEqual(m.fired, ["HIGH", "HIGH"])


class SwitchTests(unittest.TestCase):
    def test_master_switch_off_blocks_alerts(self):
        m = make_monitor(enabled=False)
        m._check_alerts(reading(5, False))
        self.assertEqual(m.fired, [])

    def test_single_alert_switch_off_blocks_only_that_alert(self):
        m = make_monitor(low_alert_enabled=False)
        m._check_alerts(reading(5, False))
        m._check_alerts(reading(95, True))
        self.assertEqual(m.fired, ["HIGH"])

    def test_snooze_blocks_alerts_and_rearms_them(self):
        m = make_monitor()
        m._check_alerts(reading(20, False))
        m.snooze(5)
        m._check_alerts(reading(19, False))
        self.assertEqual(m.fired, ["LOW"])     # still snoozed
        m.snooze_until = 0                      # snooze over
        m._check_alerts(reading(19, False))
        self.assertEqual(m.fired, ["LOW", "LOW"])

    def test_no_battery_never_alerts(self):
        m = make_monitor()
        m._check_alerts(BatteryInfo(percent=100, power_plugged=True, secsleft=-2, has_battery=False))
        self.assertEqual(m.fired, [])


class LoadSettingsTests(unittest.TestCase):
    def load(self, saved):
        """Load a settings file with the given content, without touching real settings or the registry."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "settings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write(saved if isinstance(saved, str) else json.dumps(saved))
            with mock.patch.object(config_module, "SETTINGS_FILE", path), \
                 mock.patch.object(config_module.AppConfig, "is_registry_startup_enabled", return_value=False):
                return config_module.AppConfig()

    def test_valid_values_are_kept(self):
        cfg = self.load({"low_threshold": 15, "battery_name": "Mine"})
        self.assertEqual(cfg.get("low_threshold"), 15)
        self.assertEqual(cfg.get("battery_name"), "Mine")

    def test_text_where_a_number_belongs_falls_back_to_default(self):
        cfg = self.load({"low_threshold": "20", "check_interval_seconds": "10"})
        self.assertEqual(cfg.get("low_threshold"), config_module.DEFAULT_SETTINGS["low_threshold"])
        self.assertEqual(cfg.get("check_interval_seconds"), config_module.DEFAULT_SETTINGS["check_interval_seconds"])

    def test_unknown_keys_are_ignored(self):
        cfg = self.load({"surprise": 1})
        self.assertNotIn("surprise", cfg.settings)

    def test_corrupt_file_gives_defaults(self):
        cfg = self.load("{ not json")
        self.assertEqual(cfg.settings, config_module.DEFAULT_SETTINGS | {"auto_start": False})


if __name__ == "__main__":
    unittest.main()
