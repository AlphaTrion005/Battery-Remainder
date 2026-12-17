"""
Battery-life estimates for the dashboard's "Battery Life" card.

Pure logic with no UI: DrainTracker measures how fast the battery drains while on
battery power, and estimate_life() turns a battery reading into the three tiles
(time remaining, time until the low alert, full-charge runtime).
"""

import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from battery_monitor import BatteryInfo


@dataclass
class LifeTile:
    value: str  # big text, e.g. "1h 49m"
    note: str   # small caption under it, e.g. "Windows estimate"


@dataclass
class LifeEstimate:
    remaining: LifeTile
    to_low: LifeTile
    full_charge: LifeTile


def format_duration(seconds: float) -> str:
    """'1h 05m' for an hour or more, otherwise '12m' (never less than 1m)."""
    mins = int(seconds // 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}h {mins:02d}m"
    return f"{max(mins, 1)}m"


class DrainTracker:
    """Measures the discharge rate (%/hour) from this session's readings.

    A sample is recorded each time the level drops while on battery. Plugging in,
    or the level rising (recalibration), starts the measurement over.
    """

    WINDOW_S = 7200     # use at most the last 2 hours of samples
    MIN_DROP = 2        # need at least this many % of drop ...
    MIN_SPAN_S = 300    # ... over at least 5 minutes before reporting a rate

    def __init__(self):
        self._samples: List[Tuple[float, int]] = []  # (timestamp, percent)

    def add(self, info: BatteryInfo, now: Optional[float] = None):
        samples = self._samples
        if not info.has_battery or info.power_plugged:
            samples.clear()
            return
        now = time.time() if now is None else now
        if samples and info.percent > samples[-1][1]:
            samples.clear()  # level rose (recalibration) - restart measurement
        if not samples or info.percent < samples[-1][1]:
            samples.append((now, info.percent))
        while len(samples) > 1 and now - samples[0][0] > self.WINDOW_S:
            samples.pop(0)

    @property
    def rate(self) -> Optional[float]:
        """Average discharge in %/hour, or None until there is enough data."""
        s = self._samples
        if len(s) < 2:
            return None
        dp = s[0][1] - s[-1][1]
        dt = s[-1][0] - s[0][0]
        if dp >= self.MIN_DROP and dt >= self.MIN_SPAN_S:
            return dp / (dt / 3600.0)
        return None


def estimate_life(info: BatteryInfo, low_threshold: int, rate: Optional[float]) -> LifeEstimate:
    """Build the three Battery Life tiles for a reading and a measured drain rate."""
    if not info.has_battery:
        return LifeEstimate(LifeTile("--", "no battery"), LifeTile("--", ""), LifeTile("--", ""))

    secs_known = info.secsleft >= 0

    # Tile 1: time remaining
    if info.power_plugged:
        remaining = LifeTile("Full" if info.percent >= 99 else "Charging", "on AC power")
    elif secs_known:
        remaining = LifeTile(format_duration(info.secsleft), "Windows estimate")
    elif rate:
        remaining = LifeTile(format_duration(info.percent / rate * 3600), "from measured drain")
    else:
        remaining = LifeTile("Estimating…", "")

    # Tile 2: time until the low-battery alert fires
    if info.power_plugged:
        to_low = LifeTile("--", "not discharging")
    elif info.percent <= low_threshold:
        to_low = LifeTile("Now", f"at or below {low_threshold}%")
    else:
        if secs_known and info.percent > 0:
            secs = info.secsleft * (info.percent - low_threshold) / info.percent
        elif rate:
            secs = (info.percent - low_threshold) / rate * 3600
        else:
            secs = None
        if secs is None:
            to_low = LifeTile("Estimating…", "")
        else:
            to_low = LifeTile(format_duration(secs), f"until {low_threshold}%")

    # Tile 3: projected runtime from 100% at the measured drain rate
    if rate:
        full_charge = LifeTile(format_duration(100 / rate * 3600), f"{rate:.1f}%/hour drain")
    elif info.power_plugged:
        full_charge = LifeTile("--", "unplug to measure")
    else:
        full_charge = LifeTile("Measuring…", "needs ~5 min on battery")

    return LifeEstimate(remaining, to_low, full_charge)
