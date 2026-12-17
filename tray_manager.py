"""
System Tray manager for Battery Reminder App.
Provides background presence, dynamic battery level icon, live tooltip, and tray menu.
"""

import logging
import threading
from typing import Callable, Optional
from PIL import Image, ImageDraw
import pystray
from battery_monitor import BatteryInfo
from ui_theme import level_color

log = logging.getLogger("tray")


class TrayManager:
    def __init__(
        self,
        config,
        on_show_dashboard: Callable[[], None],
        on_show_settings: Callable[[], None],
        on_toggle_enabled: Callable[[bool], None],
        on_test_alert: Callable[[str], None],
        on_quit_app: Callable[[], None]
    ):
        self.config = config
        self.on_show_dashboard = on_show_dashboard
        self.on_show_settings = on_show_settings
        self.on_toggle_enabled = on_toggle_enabled
        self.on_test_alert = on_test_alert
        self.on_quit_app = on_quit_app

        self.icon: Optional[pystray.Icon] = None
        self._thread: Optional[threading.Thread] = None
        self.current_percent = 50
        self.current_plugged = True
        self._shown = None  # (has_battery, percent, plugged) currently drawn

    def create_battery_image(self, percent: int, plugged: bool) -> Image.Image:
        """Draw high-resolution 64x64 RGBA battery icon."""
        img = Image.new("RGBA", (64, 64), color=(0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # Outer casing bounds
        body_x0, body_y0 = 6, 18
        body_x1, body_y1 = 52, 46
        outline_color = (240, 240, 245, 255)

        # Main battery body rounded rectangle
        d.rounded_rectangle([body_x0, body_y0, body_x1, body_y1], radius=7, outline=outline_color, width=3)
        # Battery terminal bump on the right
        d.rounded_rectangle([52, 26, 56, 38], radius=3, fill=outline_color)

        fill_color = level_color(percent)  # same red/orange/blue/green rule as the dashboard

        # Inner fill rectangle
        inner_w = body_x1 - body_x0 - 8
        fill_pixels = max(3, int(inner_w * (max(1, min(100, percent)) / 100.0)))
        d.rounded_rectangle(
            [body_x0 + 4, body_y0 + 4, body_x0 + 4 + fill_pixels, body_y1 - 4],
            radius=4,
            fill=fill_color
        )

        # Draw charging lightning bolt if plugged in
        if plugged:
            bolt_points = [(33, 12), (24, 32), (31, 32), (28, 52), (42, 29), (34, 29)]
            d.polygon(bolt_points, fill=(255, 230, 0, 255), outline=(20, 20, 20, 220))

        return img

    def create_no_battery_image(self) -> Image.Image:
        """Draw a gray, empty battery outline with a slash through it."""
        img = Image.new("RGBA", (64, 64), color=(0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        gray = (147, 153, 178, 255)
        d.rounded_rectangle([6, 18, 52, 46], radius=7, outline=gray, width=3)
        d.rounded_rectangle([52, 26, 56, 38], radius=3, fill=gray)
        d.line([(12, 52), (50, 12)], fill=(239, 68, 68, 255), width=4)
        return img

    def _build_menu(self):
        """Construct the system tray context menu."""
        def _get_enabled_check(item):
            return self.config.get("enabled", True)

        def _on_toggle(icon, item):
            new_val = not self.config.get("enabled", True)
            self.config.set("enabled", new_val)
            self.on_toggle_enabled(new_val)

        return pystray.Menu(
            pystray.MenuItem("⚡ Battery Reminder", lambda icon, item: self.on_show_dashboard(), default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Open Dashboard", lambda icon, item: self.on_show_dashboard()),
            pystray.MenuItem("⚙️ Settings", lambda icon, item: self.on_show_settings()),
            pystray.MenuItem(
                "Reminders Enabled",
                _on_toggle,
                checked=_get_enabled_check
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda item: f"Test Low Alert ({self.config.get('low_threshold', 10)}%)",
                lambda icon, item: self.on_test_alert("LOW")
            ),
            pystray.MenuItem(
                lambda item: f"Test High Alert ({self.config.get('high_threshold', 90)}%)",
                lambda icon, item: self.on_test_alert("HIGH")
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit App", lambda icon, item: self.on_quit_app())
        )

    def start(self):
        """Launch the system tray icon in a dedicated daemon thread."""
        initial_img = self.create_battery_image(self.current_percent, self.current_plugged)
        self.icon = pystray.Icon(
            "BatteryReminder",
            initial_img,
            f"Battery Reminder: {self.current_percent}%",
            self._build_menu()
        )

        def _run():
            try:
                self.icon.run()
            except Exception:
                log.exception("Tray loop crashed")

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def update_state(self, info: BatteryInfo):
        """Update the icon image and tooltip based on new battery info."""
        if not self.icon:
            return

        self.current_percent = info.percent
        self.current_plugged = info.power_plugged

        state = (info.has_battery, info.percent, info.power_plugged)
        if state == self._shown:
            return  # nothing changed since the last redraw

        try:
            if not info.has_battery:
                self.icon.icon = self.create_no_battery_image()
                self.icon.title = "Battery Reminder: No battery detected (AC power)"
            else:
                self.icon.icon = self.create_battery_image(info.percent, info.power_plugged)
                plug_sym = "⚡ Plugged in" if info.power_plugged else "🔋 On Battery"
                self.icon.title = f"Battery: {info.percent}% ({plug_sym})"
            self._shown = state
        except Exception:
            log.exception("Error updating tray icon")

    def stop(self):
        """Cleanly remove the icon from the system tray."""
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                log.debug("Tray icon already stopped", exc_info=True)
