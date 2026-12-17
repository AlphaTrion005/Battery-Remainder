"""
Battery health reader for Battery Reminder App.
Uses Windows' built-in `powercfg /batteryreport /xml` (no admin rights needed) to read
design vs. full-charge capacity, cycle count and battery identity.
"""

import logging
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger("health")


@dataclass
class BatteryHealth:
    design_mwh: int
    full_mwh: int
    cycle_count: Optional[int]  # None when the battery doesn't report it
    chemistry: str
    manufacturer: str
    battery_id: str

    @property
    def health_percent(self) -> float:
        if self.design_mwh <= 0:
            return 0.0
        return max(0.0, min(100.0, self.full_mwh / self.design_mwh * 100.0))

    @property
    def rating(self) -> str:
        pct = self.health_percent
        if pct >= 90:
            return "Excellent"
        if pct >= 80:
            return "Good"
        if pct >= 60:
            return "Fair"
        return "Poor - consider replacement"


def _local(tag: str) -> str:
    """Strip any XML namespace from a tag name."""
    return tag.rsplit("}", 1)[-1]


def _child_text(elem: ET.Element, name: str) -> str:
    for child in elem:
        if _local(child.tag) == name:
            return (child.text or "").strip()
    return ""


def _to_int(text: str) -> Optional[int]:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def read_battery_health() -> Optional[BatteryHealth]:
    """Return battery health data, or None if there is no battery or the report fails.

    Blocking (powercfg takes a few seconds): call from a background thread.
    """
    fd, path = tempfile.mkstemp(suffix=".xml", prefix="battery_report_")
    os.close(fd)
    try:
        subprocess.run(
            ["powercfg", "/batteryreport", "/xml", "/output", path],
            capture_output=True,
            timeout=30,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
            check=True
        )
        root = ET.parse(path).getroot()
        for elem in root.iter():
            if _local(elem.tag) != "Battery":
                continue
            design = _to_int(_child_text(elem, "DesignCapacity"))
            full = _to_int(_child_text(elem, "FullChargeCapacity"))
            if not design or full is None:
                continue
            cycles = _to_int(_child_text(elem, "CycleCount"))
            return BatteryHealth(
                design_mwh=design,
                full_mwh=full,
                cycle_count=cycles if cycles else None,  # 0 means "not reported"
                chemistry=_child_text(elem, "Chemistry"),
                manufacturer=_child_text(elem, "Manufacturer"),
                battery_id=_child_text(elem, "Id"),
            )
        return None
    except Exception:
        log.warning("Could not read battery report", exc_info=True)
        return None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
