"""Where the app keeps its files (settings, logs, generated icon).

Run from source: next to the code, as always.
Run as a packaged .exe: %APPDATA%\\BatteryReminder, because the exe's own folder may be
read-only and a one-file exe unpacks itself to a temporary folder that is deleted on exit.
"""

import os
import sys

FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.dirname(sys.executable), "BatteryReminder")
    os.makedirs(DATA_DIR, exist_ok=True)
else:
    DATA_DIR = os.path.dirname(os.path.abspath(__file__))
