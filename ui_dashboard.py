"""
Main Battery Reminder window.

Owns only the window itself: the top bar (brand, master on/off switch, Dashboard /
Settings switcher) and the wiring between the two pages, which live in their own
modules:
    dashboard_view.py  - live battery card, Battery Life estimates, quick sliders
    settings_view.py   - the Alerts / Sound / System / Battery settings tabs
The pages never touch each other directly: when a change affects both (a threshold,
the battery name, a reset to defaults) it comes here and is pushed to each page.
"""

import logging
from typing import Callable

import customtkinter as ctk

from battery_monitor import BatteryInfo
from dashboard_view import DashboardView
from settings_view import SettingsView
from ui_theme import COLOR_BG, COLOR_BLUE, COLOR_GREEN, COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY

log = logging.getLogger("ui")


class BatteryDashboard(ctk.CTk):
    def __init__(
        self,
        config,
        sound_manager,
        on_trigger_test_alert: Callable[[str], None]
    ):
        super().__init__()
        self.config = config
        self.sound_manager = sound_manager
        self.on_trigger_test_alert = on_trigger_test_alert

        # Window configuration
        self.title("Battery Reminder")
        self.geometry("580x780")
        self.minsize(540, 740)
        self.configure(fg_color=COLOR_BG)

        # Set CTk appearance
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._build_top_nav()

        # Content area holding the two pages
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=20, pady=(6, 16))

        self.dashboard_view = DashboardView(
            content,
            config,
            on_threshold_change=self._on_threshold_change,
            on_trigger_test_alert=on_trigger_test_alert,
            on_show_settings=self.show_settings,
            on_hide_to_tray=self.hide_to_tray,
        )
        self.settings_view = SettingsView(
            content,
            config,
            sound_manager,
            on_threshold_change=self._on_threshold_change,
            on_battery_name_changed=self.dashboard_view.set_battery_name,
            on_settings_reset=self._on_settings_reset,
        )

        # Show initial view
        self.show_dashboard()

        # Intercept window close button (X) to minimize to tray
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

    # =========================================================================
    # TOP BAR
    # =========================================================================
    def _build_top_nav(self):
        """Top navigation bar with brand, view switcher, and master switch."""
        nav_bar = ctk.CTkFrame(self, fg_color="transparent")
        nav_bar.pack(fill="x", padx=20, pady=(16, 8))

        # Brand on left
        brand_frame = ctk.CTkFrame(nav_bar, fg_color="transparent")
        brand_frame.pack(side="left")

        ctk.CTkLabel(
            brand_frame,
            text="⚡",
            font=ctk.CTkFont(family="Segoe UI", size=24),
            text_color=COLOR_BLUE
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            brand_frame,
            text="Battery Reminder",
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(side="left")

        # View switcher on the right
        self.view_seg = ctk.CTkSegmentedButton(
            nav_bar,
            values=["Dashboard", "Settings"],
            command=self._on_tab_change,
            selected_color=COLOR_BLUE,
            selected_hover_color="#0284c7",
            unselected_color="#313244",
            unselected_hover_color="#45475a",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32
        )
        self.view_seg.set("Dashboard")
        self.view_seg.pack(side="right", padx=(10, 0))

        # Master reminders switch and its ACTIVE / PAUSED label
        self.master_status_lbl = ctk.CTkLabel(
            nav_bar,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold")
        )
        self.master_status_lbl.pack(side="right", padx=(0, 6))

        self.master_switch = ctk.CTkSwitch(
            nav_bar,
            text="",
            command=self._on_master_toggle,
            width=42,
            progress_color=COLOR_GREEN
        )
        self.master_switch.pack(side="right")
        self.set_master_enabled(self.config.get("enabled", True))

    def set_master_enabled(self, enabled: bool):
        """Show the master reminders state (does not change the setting itself).

        Called from the tray toggle and after a reset, so the switch always matches.
        """
        if enabled:
            self.master_switch.select()
        else:
            self.master_switch.deselect()
        self.master_status_lbl.configure(
            text="ACTIVE" if enabled else "PAUSED",
            text_color=COLOR_GREEN if enabled else COLOR_TEXT_MUTED
        )

    def _on_master_toggle(self):
        enabled = bool(self.master_switch.get())
        self.config.set("enabled", enabled)
        self.set_master_enabled(enabled)
        self.sound_manager.play_button_click()

    # =========================================================================
    # KEEPING THE TWO PAGES IN SYNC
    # =========================================================================
    def _on_threshold_change(self, kind: str, value: int):
        """A threshold slider moved on either page: save it and show it on both."""
        self.config.set(f"{kind}_threshold", value)
        self.dashboard_view.set_threshold(kind, value)
        self.settings_view.set_threshold(kind, value)

    def _on_settings_reset(self):
        """Settings were reset to defaults: refresh everything outside the Settings page."""
        self.set_master_enabled(self.config.get("enabled", True))
        self.dashboard_view.refresh_from_config()

    # =========================================================================
    # VIEW SWITCHING
    # =========================================================================
    def _on_tab_change(self, tab_name: str):
        if tab_name == "Dashboard":
            self.show_dashboard()
        else:
            self.show_settings()

    def show_dashboard(self):
        """Display the live metrics Dashboard view."""
        self._show_view("Dashboard", self.dashboard_view, self.settings_view)

    def show_settings(self):
        """Display the Settings view."""
        self._show_view("Settings", self.settings_view, self.dashboard_view)

    def _show_view(self, name: str, show, hide):
        self.view_seg.set(name)
        hide.pack_forget()
        show.pack(fill="both", expand=True)
        self.deiconify()
        self.lift()
        self.focus_force()

    def hide_to_tray(self):
        """Minimize window to system tray silently."""
        self.withdraw()

    def show_window(self):
        """Restore window from tray to foreground."""
        self.show_dashboard()

    # =========================================================================
    # LIVE UPDATES
    # =========================================================================
    def update_metrics(self, info: BatteryInfo):
        """Thread-safe: called from the monitor thread with each new battery reading."""
        self.after(0, self.dashboard_view.apply_metrics, info)
