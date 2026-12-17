"""
Configuration and settings management for Battery Reminder App.
Handles JSON persistence and Windows startup registry integration.
"""

import atexit
import json
import logging
import os
import sys
import threading
import winreg
from typing import Optional

from app_paths import DATA_DIR, FROZEN

log = logging.getLogger("config")

SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_KEY_NAME = "BatteryReminderApp"

DEFAULT_SETTINGS = {
    "enabled": True,                  # Master toggle for reminders
    "low_threshold": 10,              # Low battery alert threshold (%)
    "high_threshold": 90,             # High battery alert threshold (%)
    "low_alert_enabled": True,        # Enable low battery alerts
    "high_alert_enabled": True,       # Enable high battery alerts
    "sound_enabled": True,            # Play audible notification chime
    "sound_volume": 70,               # Chime volume (0-100%)
    "snooze_minutes": 10,            # Default snooze duration in minutes
    "check_interval_seconds": 5,      # Polling interval in seconds
    "auto_start": False,              # Launch on Windows startup
    "start_minimized": False,         # Start hidden in system tray
    "battery_name": "Internal Battery"  # Label shown for the battery
}


def get_pythonw_path() -> str:
    """Find the pythonw.exe binary for windowless background execution."""
    dir_name = os.path.dirname(sys.executable)
    candidates = [
        os.path.join(dir_name, "pythonw.exe"),
        os.path.join(dir_name, "Scripts", "pythonw.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Python", "bin", "pythonw.exe"),
        sys.executable  # Fallback to current python.exe
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return sys.executable


class AppConfig:
    """Thread-safe settings store with debounced, atomic saves.

    set() updates memory immediately and schedules a write SAVE_DELAY seconds after
    the last change, so a slider drag produces one disk write instead of dozens.
    Settings are read and written from the UI, tray and monitor threads, so all
    access goes through one lock. Call flush() before exiting to write pending changes.
    """

    SAVE_DELAY = 0.5  # seconds of quiet before pending changes are written

    def __init__(self):
        self._lock = threading.RLock()
        self._save_timer: Optional[threading.Timer] = None
        self._dirty = False
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()
        # Synchronize auto_start setting with actual Windows registry state
        reg_state = self.is_registry_startup_enabled()
        if reg_state != self.settings.get("auto_start", False):
            self.settings["auto_start"] = reg_state
        atexit.register(self.flush)  # safety net if the app exits without calling flush()

    def load(self):
        """Load settings from JSON file if it exists. A corrupt file is kept aside as .bad."""
        if not os.path.exists(SETTINGS_FILE):
            return
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                for k, v in data.items():
                    if k not in DEFAULT_SETTINGS:
                        continue
                    if type(v) is not type(DEFAULT_SETTINGS[k]):
                        log.warning("Ignoring %s=%r in settings.json (expected %s); using default",
                                    k, v, type(DEFAULT_SETTINGS[k]).__name__)
                        continue
                    self.settings[k] = v
        except (OSError, ValueError) as e:
            log.warning("Could not read %s (%s); using defaults", SETTINGS_FILE, e)
            try:
                os.replace(SETTINGS_FILE, SETTINGS_FILE + ".bad")
                log.warning("Unreadable settings kept as %s.bad", SETTINGS_FILE)
            except OSError:
                pass

    def save(self):
        """Write settings to disk now (atomically: temp file, then replace)."""
        with self._lock:
            if self._save_timer is not None:
                self._save_timer.cancel()
                self._save_timer = None
            snapshot = dict(self.settings)
            self._dirty = False
            tmp_path = SETTINGS_FILE + ".tmp"
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(snapshot, f, indent=4)
                os.replace(tmp_path, SETTINGS_FILE)
                log.debug("Settings saved")
            except OSError:
                self._dirty = True  # keep it pending; a later save or flush() retries
                log.exception("Could not save settings to %s", SETTINGS_FILE)

    def _schedule_save(self):
        with self._lock:
            self._dirty = True
            if self._save_timer is not None:
                self._save_timer.cancel()
            self._save_timer = threading.Timer(self.SAVE_DELAY, self._save_if_dirty)
            self._save_timer.daemon = True
            self._save_timer.start()

    def _save_if_dirty(self):
        with self._lock:
            if self._dirty:
                self.save()

    def flush(self):
        """Write any pending change immediately (call on shutdown)."""
        self._save_if_dirty()

    def get(self, key, default=None):
        """Retrieve a configuration value."""
        with self._lock:
            return self.settings.get(key, default if default is not None else DEFAULT_SETTINGS.get(key))

    def set(self, key, value):
        """Set a configuration value; it is saved to disk shortly after the last change."""
        with self._lock:
            if self.settings.get(key) == value:
                return  # unchanged: nothing to save
            self.settings[key] = value
            self._schedule_save()

    def reset_to_defaults(self):
        """Reset all configuration settings back to factory defaults."""
        with self._lock:
            self.settings = dict(DEFAULT_SETTINGS)
            self.save()
        self.set_startup(DEFAULT_SETTINGS.get("auto_start", False))
        log.info("Settings reset to defaults")

    def is_registry_startup_enabled(self) -> bool:
        """Check if Windows startup registry entry exists."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, STARTUP_KEY_NAME)
                return bool(val)
        except (FileNotFoundError, OSError):
            return False

    def set_startup(self, enable: bool) -> bool:
        """Add or remove app from Windows startup registry."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_ALL_ACCESS) as key:
                if enable:
                    if FROZEN:  # packaged exe: it is its own launcher
                        cmd = f'"{sys.executable}" --minimized'
                    else:       # from source: pythonw runs main.py silently
                        main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
                        cmd = f'"{get_pythonw_path()}" "{main_py}" --minimized'
                    winreg.SetValueEx(key, STARTUP_KEY_NAME, 0, winreg.REG_SZ, cmd)
                    self.set("auto_start", True)
                    return True
                else:
                    try:
                        winreg.DeleteValue(key, STARTUP_KEY_NAME)
                    except FileNotFoundError:
                        pass
                    self.set("auto_start", False)
                    return True
        except OSError:
            log.exception("Could not %s Windows startup entry", "add" if enable else "remove")
            return False
