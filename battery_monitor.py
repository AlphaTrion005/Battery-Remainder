"""
Battery monitoring engine for Battery Reminder App.
Periodically polls battery metrics, tracks power states, and triggers intelligent alerts.
"""

import logging
import threading
import time
from typing import Callable, Optional
import psutil

log = logging.getLogger("monitor")


class BatteryInfo:
    def __init__(self, percent: int, power_plugged: bool, secsleft: int, battery_name: str = "Internal Battery",
                 has_battery: bool = True):
        self.percent = percent
        self.power_plugged = power_plugged
        self.secsleft = secsleft
        self.battery_name = battery_name
        self.has_battery = has_battery

    @property
    def status_text(self) -> str:
        if not self.has_battery:
            return "No battery detected (AC power)"
        if self.power_plugged:
            if self.percent >= 99:
                return "Fully Charged (AC Connected)"
            return "Charging (AC Connected)"
        return "Discharging (On Battery)"

    @property
    def formatted_time(self) -> str:
        if not self.has_battery:
            return "No battery detected"
        if self.power_plugged:
            if self.percent >= 99:
                return "Fully charged"
            return "Charging (AC connected)"
        if self.secsleft == psutil.POWER_TIME_UNKNOWN or self.secsleft < 0:
            return "Estimating remaining time..."
        hours = self.secsleft // 3600
        mins = (self.secsleft % 3600) // 60
        if hours > 0:
            return f"{hours}h {mins}m remaining"
        return f"{mins}m remaining"


class BatteryMonitor:
    def __init__(self, config):
        self.config = config
        self.battery_name = self.config.get("battery_name")

        self._running = False
        self._thread: Optional[threading.Thread] = None

        # Callbacks
        self.on_update: Optional[Callable[[BatteryInfo], None]] = None
        self.on_alert: Optional[Callable[[str, BatteryInfo], None]] = None
        self.on_state_change: Optional[Callable[[bool], None]] = None  # Called when plugged/unplugged

        # State management
        self.last_plugged_state: Optional[bool] = None
        self.low_alert_fired_for_cycle = False
        self.high_alert_fired_for_cycle = False
        self.snooze_until: float = 0.0

    def get_current_info(self) -> BatteryInfo:
        """Fetch current snapshot of battery metrics."""
        battery = psutil.sensors_battery()
        if battery is None:
            # Fallback for systems without recognized battery sensor
            return BatteryInfo(percent=100, power_plugged=True, secsleft=-2, battery_name="AC Powered / No Battery",
                               has_battery=False)
        return BatteryInfo(
            percent=int(battery.percent),
            power_plugged=bool(battery.power_plugged),
            secsleft=int(battery.secsleft),
            battery_name=self.battery_name
        )

    def snooze(self, minutes: int):
        """Snooze alerts for specified duration in minutes and reset cycle trigger flags."""
        self.snooze_until = time.time() + (minutes * 60)
        log.info("Alerts snoozed for %d minutes", minutes)
        # Reset cycle flags so that when snooze expires, alert can trigger again
        self.low_alert_fired_for_cycle = False
        self.high_alert_fired_for_cycle = False

    def is_snoozed(self) -> bool:
        """Check if alerts are currently snoozed."""
        return time.time() < self.snooze_until

    def start(self, on_update=None, on_alert=None, on_state_change=None):
        """Start the background monitoring loop."""
        self.on_update = on_update
        self.on_alert = on_alert
        self.on_state_change = on_state_change
        self._running = True

        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the background monitoring loop."""
        self._running = False

    def _monitor_loop(self):
        while self._running:
            try:
                info = self.get_current_info()

                # Check if charging state changed
                if self.last_plugged_state is not None and self.last_plugged_state != info.power_plugged:
                    # Reset cycle triggers when charger status toggles
                    if info.power_plugged:
                        # User plugged in charger: reset low alert cycle so it can trigger next discharge
                        self.low_alert_fired_for_cycle = False
                    else:
                        # User unplugged charger: reset high alert cycle so it can trigger next charge
                        self.high_alert_fired_for_cycle = False

                    log.info("Charger %s at %d%%", "connected" if info.power_plugged else "disconnected", info.percent)
                    if self.on_state_change:
                        self.on_state_change(info.power_plugged)

                self.last_plugged_state = info.power_plugged

                # Trigger GUI update callback
                if self.on_update:
                    self.on_update(info)

                # Evaluate Alert Conditions
                self._check_alerts(info)

            except Exception:
                log.exception("Error in monitoring cycle")

            interval = max(2, self.config.get("check_interval_seconds", 5))
            time.sleep(interval)

    def _check_alerts(self, info: BatteryInfo):
        """Evaluate thresholds and trigger alerts when appropriate."""
        # No battery detected (e.g. desktop PC): there is nothing to alert about
        if not info.has_battery:
            return

        # If master reminder toggle is disabled, skip all alerts
        if not self.config.get("enabled", True):
            return

        # If currently snoozed, skip alerts
        if self.is_snoozed():
            return

        low_thresh = self.config.get("low_threshold", 10)
        high_thresh = self.config.get("high_threshold", 90)
        low_enabled = self.config.get("low_alert_enabled", True)
        high_enabled = self.config.get("high_alert_enabled", True)

        # Condition 1: Low Battery Alert
        # Triggers when battery is at or below threshold AND user is on battery power (discharging)
        if low_enabled and not info.power_plugged and info.percent <= low_thresh:
            if not self.low_alert_fired_for_cycle:
                self.low_alert_fired_for_cycle = True
                log.info("LOW alert at %d%% (threshold %d%%)", info.percent, low_thresh)
                if self.on_alert:
                    self.on_alert("LOW", info)

        # If battery rises back above low_thresh + 3% (e.g. while charged), reset low alert
        elif info.percent > low_thresh + 3:
            self.low_alert_fired_for_cycle = False

        # Condition 2: High Battery Alert
        # Triggers when battery is at or above threshold AND user is plugged in (charging)
        if high_enabled and info.power_plugged and info.percent >= high_thresh:
            if not self.high_alert_fired_for_cycle:
                self.high_alert_fired_for_cycle = True
                log.info("HIGH alert at %d%% (threshold %d%%)", info.percent, high_thresh)
                if self.on_alert:
                    self.on_alert("HIGH", info)

        # If battery drops back below high_thresh - 3% (e.g. while discharged), reset high alert
        elif info.percent < high_thresh - 3:
            self.high_alert_fired_for_cycle = False
