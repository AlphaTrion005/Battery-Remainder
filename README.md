# ⚡ Battery Reminder App

A sleek, lightweight desktop utility for Windows designed to protect your laptop battery lifespan and provide real-time charging status with on-screen pop-up reminders and audio notifications.

---

## ✨ Features

- 🔋 **Live Battery Monitoring**: Continuously polls battery percentage, AC adapter connection status, and estimated runtime or charging time. On a PC with no battery, the dashboard and tray say so instead of raising alerts.
- 🚨 **Smart On-Screen Pop-ups**:
  - **Low Battery Warning** (default 10%): Alerts you when discharging so you can plug in before an unexpected shutdown.
  - **High Battery Alert** (default 90%): Alerts you when charging reaches the limit so you can unplug and preserve battery longevity (less heat and high-voltage wear).
- ⏳ **Battery Life Estimates**: The dashboard shows time remaining, time until the low alert, and an estimated full-charge runtime, learned from how fast your battery has actually been draining.
- 🩺 **Battery Health**: Settings → Battery compares your battery's current full-charge capacity with its original design capacity (read from Windows' own battery report) and rates it.
- 🔕 **Enable / Disable Toggle**: One-click master toggle to pause or activate reminders from the dashboard or the system tray.
- 💻 **Runs in the Background**: Minimizes to the Windows System Tray with a live battery indicator, charging lightning bolt, and context menu.
- 🚀 **Windows Startup Support**: Toggle "Launch on Windows Startup" in Settings for a silent start on boot.
- 🎛️ **Customizable Thresholds**: Low alert 5% – 40%, high alert 60% – 100%, each with its own on/off switch, adjustable from the dashboard or Settings.
- 🔔 **Chimes, Volume & Snooze**: Distinct tones for low and high alerts, an adjustable chime volume, and a snooze timer.
- 🔄 **Smart Auto-Dismissal**: The low alert dismisses itself when you plug in; the high alert dismisses itself when you unplug.

---

## 🚀 How to Run

- **Double-click `dist\BatteryReminder.exe`**: no Python needed, no window left behind (see "Sharing it as a single .exe" below to build it).
- **From source** (needs Python and `py -m pip install -r requirements.txt`): run `py main.py`. It detaches from the terminal automatically.

Command-line flags: `--minimized` (start in the tray). From source only: `--console` (stay attached to the terminal) and `--debug` (stay attached and log extra detail).

### Sharing it as a single .exe

Run `py -m pip install pyinstaller`, then double-click `build_exe.bat`. It creates `dist\BatteryReminder.exe`: one file that needs no Python, so you can send just that file.

- The exe keeps its settings and logs in `%APPDATA%\BatteryReminder`, not next to itself.
- It isn't code-signed, so Windows SmartScreen may say "Windows protected your PC": click **More info → Run anyway**.
- "Launch on Windows Startup" inside the exe registers the exe itself.

---

## 🛠️ Project Structure

- `main.py` - Application orchestrator, single-instance mutex, lifecycle and wiring between the parts.
- `battery_monitor.py` - Battery polling (`psutil`), power-state tracking, and the alert rules.
- `battery_life.py` - Drain-rate tracking and the time-remaining estimates (pure logic, no UI).
- `battery_health.py` - Reads design vs full-charge capacity from `powercfg /batteryreport`.
- `ui_dashboard.py` - The main window: top bar, master switch, and switching between the two pages.
- `dashboard_view.py` - Dashboard page: live battery card, Battery Life, quick threshold sliders.
- `settings_view.py` - Settings page with four tabs: Alerts, Sound, System, Battery.
- `ui_theme.py` - Shared colors and card/header helpers for the UI.
- `alert_dialog.py` - Top-most pop-up for low and high battery alerts.
- `tray_manager.py` - System tray icon (`pystray`) with a dynamic battery picture and menu.
- `sound_manager.py` - Alert chimes (`winsound`) with volume control.
- `config.py` - Settings store (`settings.json`) and Windows Startup registry entry.
- `app_logging.py` - Log file setup; also records crashes from any thread.
- `icon_helper.py` - Creates the app icon and sets the Windows taskbar identity.
- `test_alerts.py` - Tests for the alert rules and settings loading.
- `app_paths.py` - Where settings and logs live (project folder, or `%APPDATA%\BatteryReminder` in the exe).
- `build_exe.bat` - builds the single-file exe into `dist\`.

---

## ⚙️ Settings

Open **Settings** from the top switcher, the dashboard's "All Settings" button, or the tray menu. It has four tabs:

- **Alerts**: low and high thresholds with individual on/off switches.
- **Sound**: chimes on/off, chime volume, test buttons, and snooze length (`5m`, `10m`, `15m`, `20m`, `30m`, `45m`, `60m`).
- **System**: launch on startup, start minimized to the tray, sensor polling frequency (`2s`, `3s`, `5s`, `10s`, `15s`, `30s`), and Maintenance (open `settings.json`, reset to factory defaults).
- **Battery**: the battery's display name and the Battery Health card.

---

## 🧾 Configuration, Logs & Tests

- All preferences are saved to `settings.json`. If you edit it by hand, keep numbers as numbers (`"low_threshold": 20`, not `"20"`): a value of the wrong type is ignored and the default is used. A file that can't be read at all is kept as `settings.json.bad` and defaults are used.
- When **"Launch on Windows Startup"** is on, an entry is added at `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run\BatteryReminderApp` to start the app silently with `--minimized` at sign-in.
- Problems and crashes are written to `logs\battery_reminder.log` (rotated at 1 MB, 3 files kept).
- Run the tests with `py -m unittest -v` from this folder.
