"""
Custom on-screen floating modal pop-up window for battery alerts.
Built with CustomTkinter, top-most focus, sound effects, and smart auto-dismissal.
"""

import logging
from typing import Callable, Optional
import customtkinter as ctk
from battery_monitor import BatteryInfo
from sound_manager import SoundManager
import icon_helper
from ui_theme import COLOR_BLUE, COLOR_CARD, COLOR_GREEN, COLOR_RED, COLOR_TEXT_PRIMARY

log = logging.getLogger("alert")


class BatteryAlertDialog:
    _current_dialog: Optional['BatteryAlertDialog'] = None

    def __init__(
        self,
        parent,
        alert_type: str,
        info: BatteryInfo,
        config,
        sound_manager: SoundManager,
        on_snooze: Callable[[int], None],
        on_open_dashboard: Callable[[], None]
    ):
        # If an alert dialog is already visible, close or update it rather than stacking duplicates
        if BatteryAlertDialog._current_dialog is not None:
            try:
                BatteryAlertDialog._current_dialog.close()
            except Exception:
                log.debug("Previous alert dialog already gone", exc_info=True)

        BatteryAlertDialog._current_dialog = self

        self.parent = parent
        self.alert_type = alert_type  # "LOW" or "HIGH"
        self.info = info
        self.config = config
        self.sound_manager = sound_manager
        self.on_snooze = on_snooze
        self.on_open_dashboard = on_open_dashboard

        self.window = ctk.CTkToplevel(parent)
        self.window.title(f"Battery Alert - {info.percent}%")
        self.window.attributes("-topmost", True)
        self.window.resizable(False, False)
        icon_helper.apply_window_icon(self.window)

        # Style colors
        if self.alert_type == "LOW":
            self.accent_color = COLOR_RED       # Vibrant Red
            self.accent_hover = "#dc2626"
            self.bg_badge = "#450a0a"
            self.title_text = f"BATTERY LOW ({info.percent}%)"
            self.icon_symbol = "⚠️"
            self.advice_text = (
                f"Battery level dropped to {info.percent}%.\n"
                "Please connect your AC charger immediately to prevent shutdown."
            )
            # Play low battery warning sound
            self.sound_manager.play_low_battery_chime()
        else:
            self.accent_color = COLOR_GREEN       # Emerald Green
            self.accent_hover = "#059669"
            self.bg_badge = "#064e3b"
            self.title_text = f"BATTERY CHARGED ({info.percent}%)"
            self.icon_symbol = "⚡"
            self.advice_text = (
                f"Battery has reached {info.percent}%.\n"
                "Unplug your charger now to preserve battery health and longevity."
            )
            # Play high battery success melody
            self.sound_manager.play_high_battery_chime()

        self._build_ui()
        self._center_window(460, 310)
        self.window.lift()
        self.window.focus_force()

        # Handle user closing via window 'X'
        self.window.protocol("WM_DELETE_WINDOW", self.close)

    def _center_window(self, width: int, height: int):
        self.window.update_idletasks()
        screen_w = self.window.winfo_screenwidth()
        screen_h = self.window.winfo_screenheight()
        x = (screen_w - width) // 2
        y = (screen_h - height) // 2
        self.window.geometry(f"{width}x{height}+{x}+{y}")

    def _build_ui(self):
        # Outer Card with Accent Border
        self.card = ctk.CTkFrame(
            self.window,
            corner_radius=16,
            border_width=2,
            border_color=self.accent_color,
            fg_color=COLOR_CARD
        )
        self.card.pack(fill="both", expand=True, padx=12, pady=12)

        # Top Header Badge
        header_frame = ctk.CTkFrame(self.card, fg_color=self.bg_badge, corner_radius=10)
        header_frame.pack(fill="x", padx=16, pady=(16, 8))

        badge_label = ctk.CTkLabel(
            header_frame,
            text=f"{self.icon_symbol}  {self.title_text}",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=self.accent_color
        )
        badge_label.pack(pady=8)

        # Main percentage and icon row
        metric_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        metric_frame.pack(fill="x", padx=20, pady=8)

        self.percent_label = ctk.CTkLabel(
            metric_frame,
            text=f"{self.info.percent}%",
            font=ctk.CTkFont(family="Segoe UI", size=44, weight="bold"),
            text_color="#f8fafc"
        )
        self.percent_label.pack(side="left", padx=(10, 16))

        info_box = ctk.CTkFrame(metric_frame, fg_color="transparent")
        info_box.pack(side="left", fill="both", expand=True)

        status_lbl = ctk.CTkLabel(
            info_box,
            text=self.info.status_text,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=self.accent_color,
            anchor="w"
        )
        status_lbl.pack(anchor="w")

        self.advice_label = ctk.CTkLabel(
            info_box,
            text=self.advice_text,
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#94a3b8",
            justify="left",
            wraplength=260,
            anchor="w"
        )
        self.advice_label.pack(anchor="w", pady=(2, 0))

        # Status note / auto-dismiss notice
        self.notice_label = ctk.CTkLabel(
            self.card,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLOR_BLUE
        )
        self.notice_label.pack(pady=(0, 4))

        # Action Buttons Row
        btn_frame = ctk.CTkFrame(self.card, fg_color="transparent")
        btn_frame.pack(fill="x", padx=16, pady=(8, 16))

        snooze_mins = self.config.get("snooze_minutes", 10)
        self.snooze_btn = ctk.CTkButton(
            btn_frame,
            text=f"Snooze ({snooze_mins}m)",
            command=self._handle_snooze,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_TEXT_PRIMARY,
            corner_radius=8,
            height=36,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold")
        )
        self.snooze_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.dismiss_btn = ctk.CTkButton(
            btn_frame,
            text="Dismiss",
            command=self.close,
            fg_color=self.accent_color,
            hover_color=self.accent_hover,
            text_color="#ffffff",
            corner_radius=8,
            height=36,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold")
        )
        self.dismiss_btn.pack(side="left", expand=True, fill="x", padx=4)

        self.dash_btn = ctk.CTkButton(
            btn_frame,
            text="Dashboard",
            command=self._handle_dashboard,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_TEXT_PRIMARY,
            corner_radius=8,
            height=36,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold")
        )
        self.dash_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))

    def _handle_snooze(self):
        snooze_mins = self.config.get("snooze_minutes", 10)
        self.on_snooze(snooze_mins)
        self.close()

    def _handle_dashboard(self):
        self.on_open_dashboard()
        self.close()

    def on_power_state_changed(self, plugged: bool):
        """Called automatically when charger is plugged/unplugged to provide instant feedback."""
        try:
            if not self.window.winfo_exists():
                return

            if self.alert_type == "LOW" and plugged:
                self.notice_label.configure(
                    text="✓ Charger connected! Auto-dismissing...",
                    text_color=COLOR_GREEN
                )
                self.window.after(1200, self.close)
            elif self.alert_type == "HIGH" and not plugged:
                self.notice_label.configure(
                    text="✓ Charger unplugged! Auto-dismissing...",
                    text_color=COLOR_GREEN
                )
                self.window.after(1200, self.close)
        except Exception:
            log.debug("Could not update alert on power change (window closing?)", exc_info=True)

    def close(self):
        """Safely destroy the pop-up modal."""
        try:
            if BatteryAlertDialog._current_dialog == self:
                BatteryAlertDialog._current_dialog = None
            if self.window.winfo_exists():
                self.window.destroy()
        except Exception:
            log.debug("Alert window already destroyed", exc_info=True)
