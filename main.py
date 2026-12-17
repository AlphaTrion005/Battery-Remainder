"""
Battery Reminder App - Main Entry Point.
Coordinates battery monitoring, custom modal pop-up alerts, system tray, and dashboard UI.
"""

import argparse
import ctypes
import logging
import os
import subprocess
import sys
import app_logging
from app_paths import FROZEN
from alert_dialog import BatteryAlertDialog
from battery_monitor import BatteryInfo, BatteryMonitor
from config import AppConfig, get_pythonw_path
import icon_helper
from sound_manager import SoundManager
from tray_manager import TrayManager
from ui_dashboard import BatteryDashboard


# Single instance mutex name for Windows
MUTEX_NAME = "BatteryReminderApp_SingleInstance_Mutex_2026"
ERROR_ALREADY_EXISTS = 183

log = logging.getLogger("main")


def check_and_detach_console():
    """
    If launched from a console using python.exe, re-launch with windowless pythonw.exe
    and exit the console process so no PowerShell or Command Prompt window is left behind.
    """
    if FROZEN or "--console" in sys.argv or "--debug" in sys.argv:
        return  # a packaged exe is already windowless

    exe = sys.executable
    exe_name = os.path.basename(exe).lower()
    if exe_name.startswith("pythonw") or exe_name.startswith("pyw"):
        return

    # Find pythonw.exe
    pythonw_path = get_pythonw_path()
    if pythonw_path == sys.executable:
        pythonw_path = None  # no windowless interpreter found

    if pythonw_path:
        # Hide the current console window immediately so it vanishes from screen
        try:
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
        except Exception:
            log.debug("Could not hide console window", exc_info=True)

        args = [pythonw_path] + sys.argv
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        try:
            subprocess.Popen(
                args,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                close_fds=True
            )
            # Exit this console-attached process immediately to release the PowerShell terminal
            sys.exit(0)
        except OSError:
            log.warning("Could not relaunch with pythonw; continuing attached to console", exc_info=True)


class BatteryReminderApp:
    def __init__(self, start_minimized: bool = False):
        self.config = AppConfig()
        self.sound_manager = SoundManager(self.config)
        self.battery_monitor = BatteryMonitor(self.config)

        # Build Dashboard UI
        self.dashboard = BatteryDashboard(
            config=self.config,
            sound_manager=self.sound_manager,
            on_trigger_test_alert=self.trigger_test_alert
        )
        app_logging.install_tk_exception_hook(self.dashboard)

        # Build System Tray
        self.tray = TrayManager(
            config=self.config,
            on_show_dashboard=self.show_dashboard_from_tray,
            on_show_settings=self.show_settings_from_tray,
            on_toggle_enabled=self.on_tray_toggle_enabled,
            on_test_alert=self.trigger_test_alert,
            on_quit_app=self.quit_app
        )

        # Connect battery monitor callbacks
        self.battery_monitor.start(
            on_update=self.on_battery_updated,
            on_alert=self.on_battery_alert,
            on_state_change=self.on_power_state_changed
        )

        # Start system tray
        self.tray.start()

        # Handle initial display state
        if start_minimized or self.config.get("start_minimized", False):
            self.dashboard.withdraw()
        else:
            self.dashboard.show_window()

    def on_battery_updated(self, info: BatteryInfo):
        """Called periodically when battery metrics are sampled."""
        # Update UI dashboard
        self.dashboard.update_metrics(info)
        # Update system tray icon & tooltip
        self.tray.update_state(info)

    def on_power_state_changed(self, plugged: bool):
        """Called when charger is connected or disconnected."""
        def _handle():
            dlg = BatteryAlertDialog._current_dialog
            if dlg:
                dlg.on_power_state_changed(plugged)

        self.dashboard.after(0, _handle)

    def on_battery_alert(self, alert_type: str, info: BatteryInfo):
        """Triggered when low (10%) or high (90%) condition is met."""
        def _show_alert():
            BatteryAlertDialog(
                parent=self.dashboard,
                alert_type=alert_type,
                info=info,
                config=self.config,
                sound_manager=self.sound_manager,
                on_snooze=self.battery_monitor.snooze,
                on_open_dashboard=self.dashboard.show_window
            )

        self.dashboard.after(0, _show_alert)

    def trigger_test_alert(self, alert_type: str):
        """Allows testing either the 10% or 90% pop-up immediately."""
        info = self.battery_monitor.get_current_info()
        # Mock test values for preview
        if alert_type == "LOW":
            test_info = BatteryInfo(
                percent=self.config.get("low_threshold", 10),
                power_plugged=False,
                secsleft=1800,
                battery_name=info.battery_name
            )
        else:
            test_info = BatteryInfo(
                percent=self.config.get("high_threshold", 90),
                power_plugged=True,
                secsleft=-2,
                battery_name=info.battery_name
            )

        def _show():
            BatteryAlertDialog(
                parent=self.dashboard,
                alert_type=alert_type,
                info=test_info,
                config=self.config,
                sound_manager=self.sound_manager,
                on_snooze=lambda minutes: None,  # a test must not silence real alerts
                on_open_dashboard=self.dashboard.show_window
            )

        self.dashboard.after(0, _show)

    def show_dashboard_from_tray(self):
        """Restore main dashboard window on the Tkinter thread."""
        self.dashboard.after(0, self.dashboard.show_dashboard)

    def show_settings_from_tray(self):
        """Restore window directly on the Settings view on the Tkinter thread."""
        self.dashboard.after(0, self.dashboard.show_settings)

    def on_tray_toggle_enabled(self, enabled: bool):
        """Update dashboard master switch when toggled from system tray."""
        self.dashboard.after(0, self.dashboard.set_master_enabled, enabled)

    def quit_app(self):
        """Clean shutdown of all background components."""
        def _do_quit():
            dlg = BatteryAlertDialog._current_dialog
            if dlg:
                try:
                    dlg.close()
                except Exception:
                    log.debug("Alert dialog already gone at shutdown", exc_info=True)
            log.info("Shutting down")
            self.config.flush()  # write any setting changed in the last moment
            self.battery_monitor.stop()
            self.tray.stop()
            self.dashboard.quit()
            self.dashboard.destroy()
            sys.exit(0)

        self.dashboard.after(0, _do_quit)

    def run(self):
        """Start the Tkinter main event loop."""
        self.dashboard.mainloop()


def ensure_single_instance():
    """Ensure only one instance runs at a time using Windows kernel mutex."""
    try:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
        last_error = ctypes.windll.kernel32.GetLastError()
        if last_error == ERROR_ALREADY_EXISTS:
            # Another instance is already running; find and restore existing window
            hwnd = ctypes.windll.user32.FindWindowW(None, "Battery Reminder")
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                ctypes.windll.user32.SetForegroundWindow(hwnd)
            log.info("Another instance is already running; restored its window and exiting")
            sys.exit(0)
        return mutex
    except Exception:
        log.warning("Single-instance check failed", exc_info=True)
        return None


def main():
    # Log to file first, so even startup problems are recorded (pythonw has no console)
    app_logging.setup_logging(debug="--debug" in sys.argv)

    # Set Windows explicit AppUserModelID so taskbar displays app logo instead of Python logo
    icon_helper.set_app_user_model_id()
    icon_helper.ensure_icon_files()

    # If launched from a console, detach to pythonw so PowerShell/cmd is never left open
    check_and_detach_console()

    parser = argparse.ArgumentParser(description="Battery Reminder App")
    parser.add_argument("--minimized", action="store_true", help="Start directly in system tray")
    parser.add_argument("--console", action="store_true", help="Run attached to console (debug mode)")
    parser.add_argument("--debug", action="store_true", help="Stay attached to console and log DEBUG detail")
    args = parser.parse_args()

    # Prevent multiple copies
    _mutex = ensure_single_instance()
    log.info("Battery Reminder starting (pid %s, minimized=%s)", os.getpid(), args.minimized)

    app = BatteryReminderApp(start_minimized=args.minimized)
    app.run()


if __name__ == "__main__":
    main()
