"""
Settings page of the Battery Reminder window, split into short sub-tabs
(Alerts / Sound / System / Battery) so no page ever needs to scroll: Tk on Windows
can't repaint this many widgets cleanly while they scroll.

Changes that other parts of the window must reflect (thresholds, the battery name,
a reset to defaults) go out through the callbacks given to __init__.
"""

import logging
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from battery_health import read_battery_health
from ui_theme import (
    COLOR_BLUE, COLOR_BORDER, COLOR_GREEN, COLOR_ORANGE, COLOR_RED,
    COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, card_separator, create_card, group_header,
)

log = logging.getLogger("ui.settings")

# Settings sub-tabs, in display order
SETTINGS_PAGES = ["Alerts", "Sound", "System", "Battery"]


class SettingsView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        config,
        sound_manager,
        on_threshold_change: Callable[[str, int], None],
        on_battery_name_changed: Callable[[str], None],
        on_settings_reset: Callable[[], None],
    ):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.sound_manager = sound_manager
        self.on_threshold_change = on_threshold_change  # ("low" | "high", percent)
        self.on_battery_name_changed = on_battery_name_changed
        self.on_settings_reset = on_settings_reset
        self._health_loading = False
        self._build()

    def _build(self):
        self.settings_tab_seg = ctk.CTkSegmentedButton(
            self,
            values=SETTINGS_PAGES,
            command=self.show_page,
            selected_color=COLOR_BLUE,
            selected_hover_color="#0284c7",
            unselected_color="#313244",
            unselected_hover_color="#45475a",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            height=32
        )
        self.settings_tab_seg.pack(fill="x", pady=(2, 6))

        self._settings_pages = {
            name: ctk.CTkFrame(self, fg_color="transparent")
            for name in SETTINGS_PAGES
        }

        # --- PAGE "Alerts": ALERT THRESHOLDS ---
        self._settings_page = self._settings_pages["Alerts"]
        group_header(self._settings_page, "🚨 Alert Thresholds & Triggers")
        sec1_card = create_card(self._settings_page)

        # Low Threshold Setting
        row_low = ctk.CTkFrame(sec1_card, fg_color="transparent")
        row_low.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkLabel(
            row_low,
            text="Low Battery Alert",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_RED
        ).pack(side="left")

        self.set_low_val_lbl = ctk.CTkLabel(
            row_low,
            text=f"{self.config.get('low_threshold', 10)}%",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_RED
        )
        self.set_low_val_lbl.pack(side="right", padx=(0, 8))

        self.set_low_switch = ctk.CTkSwitch(
            row_low,
            text="",
            width=38,
            command=self._on_low_switch_toggle,
            progress_color=COLOR_RED
        )
        if self.config.get("low_alert_enabled", True):
            self.set_low_switch.select()
        else:
            self.set_low_switch.deselect()
        self.set_low_switch.pack(side="right")

        self.set_low_slider = ctk.CTkSlider(
            sec1_card,
            from_=5,
            to=40,
            number_of_steps=35,
            command=self._on_low_slider,
            progress_color=COLOR_RED,
            button_color=COLOR_RED,
            button_hover_color="#b91c1c"
        )
        self.set_low_slider.set(self.config.get("low_threshold", 10))
        self.set_low_slider.pack(fill="x", padx=16, pady=(4, 2))

        ctk.CTkLabel(
            sec1_card,
            text="Prompts you to plug in your charger before your laptop shuts down.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w", padx=16, pady=(0, 10))

        # Separator
        card_separator(sec1_card)

        # High Threshold Setting
        row_high = ctk.CTkFrame(sec1_card, fg_color="transparent")
        row_high.pack(fill="x", padx=16, pady=(10, 4))

        ctk.CTkLabel(
            row_high,
            text="High Battery / Full Alert",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_GREEN
        ).pack(side="left")

        self.set_high_val_lbl = ctk.CTkLabel(
            row_high,
            text=f"{self.config.get('high_threshold', 90)}%",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_GREEN
        )
        self.set_high_val_lbl.pack(side="right", padx=(0, 8))

        self.set_high_switch = ctk.CTkSwitch(
            row_high,
            text="",
            width=38,
            command=self._on_high_switch_toggle,
            progress_color=COLOR_GREEN
        )
        if self.config.get("high_alert_enabled", True):
            self.set_high_switch.select()
        else:
            self.set_high_switch.deselect()
        self.set_high_switch.pack(side="right")

        self.set_high_slider = ctk.CTkSlider(
            sec1_card,
            from_=60,
            to=100,
            number_of_steps=40,
            command=self._on_high_slider,
            progress_color=COLOR_GREEN,
            button_color=COLOR_GREEN,
            button_hover_color="#047857"
        )
        self.set_high_slider.set(self.config.get("high_threshold", 90))
        self.set_high_slider.pack(fill="x", padx=16, pady=(4, 2))

        ctk.CTkLabel(
            sec1_card,
            text="Prompts you to unplug your charger to reduce battery stress and heat.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w", padx=16, pady=(0, 12))

        # --- PAGE "Sound": AUDIO & NOTIFICATIONS ---
        self._settings_page = self._settings_pages["Sound"]
        group_header(self._settings_page, "🔔 Notifications & Sound Alerts")
        sec2_card = create_card(self._settings_page)

        # Sound Switch Row
        row_sound = ctk.CTkFrame(sec2_card, fg_color="transparent")
        row_sound.pack(fill="x", padx=16, pady=(12, 6))

        ctk.CTkLabel(
            row_sound,
            text="Play Audio Chimes",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(side="left")

        self.set_sound_switch = ctk.CTkSwitch(
            row_sound,
            text="",
            width=38,
            command=self._on_sound_toggle,
            progress_color=COLOR_BLUE
        )
        if self.config.get("sound_enabled", True):
            self.set_sound_switch.select()
        else:
            self.set_sound_switch.deselect()
        self.set_sound_switch.pack(side="right")

        # Chime volume
        row_volume = ctk.CTkFrame(sec2_card, fg_color="transparent")
        row_volume.pack(fill="x", padx=16, pady=(0, 4))

        ctk.CTkLabel(
            row_volume,
            text="Chime Volume",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLOR_TEXT_MUTED
        ).pack(side="left")

        self.set_volume_val_lbl = ctk.CTkLabel(
            row_volume,
            text=f"{self.config.get('sound_volume', 70)}%",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY,
            width=40
        )
        self.set_volume_val_lbl.pack(side="right")

        self.set_volume_slider = ctk.CTkSlider(
            row_volume,
            from_=0,
            to=100,
            number_of_steps=20,
            command=self._on_volume_change,
            progress_color=COLOR_BLUE,
            button_color=COLOR_BLUE,
            button_hover_color="#0284c7",
            width=200
        )
        self.set_volume_slider.set(self.config.get("sound_volume", 70))
        self.set_volume_slider.pack(side="right", padx=(8, 8))

        # Sound preview buttons
        sound_btns = ctk.CTkFrame(sec2_card, fg_color="transparent")
        sound_btns.pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkButton(
            sound_btns,
            text="🎵 Test Low Chime",
            command=self.sound_manager.play_low_battery_chime,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_RED,
            height=28,
            font=ctk.CTkFont(family="Segoe UI", size=11)
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))

        ctk.CTkButton(
            sound_btns,
            text="🎶 Test High Chime",
            command=self.sound_manager.play_high_battery_chime,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_GREEN,
            height=28,
            font=ctk.CTkFont(family="Segoe UI", size=11)
        ).pack(side="left", expand=True, fill="x", padx=(4, 0))

        # Separator
        card_separator(sec2_card)

        # Snooze Duration Setting
        row_snooze = ctk.CTkFrame(sec2_card, fg_color="transparent")
        row_snooze.pack(fill="x", padx=16, pady=(10, 4))

        ctk.CTkLabel(
            row_snooze,
            text="Alert Snooze Duration",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w")

        ctk.CTkLabel(
            row_snooze,
            text="How long alerts stay silenced after clicking 'Snooze':",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w", pady=(1, 6))

        current_snooze = f"{self.config.get('snooze_minutes', 10)}m"
        snooze_options = ["5m", "10m", "15m", "20m", "30m", "45m", "60m"]
        self.set_snooze_seg = ctk.CTkSegmentedButton(
            row_snooze,
            values=snooze_options,
            command=self._on_snooze_change,
            selected_color=COLOR_BLUE,
            selected_hover_color="#0284c7",
            unselected_color="#313244",
            unselected_hover_color="#45475a",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=30
        )
        self.set_snooze_seg.set(current_snooze if current_snooze in snooze_options else "10m")
        self.set_snooze_seg.pack(fill="x", pady=(2, 8))

        # --- PAGE "System": SYSTEM & STARTUP ---
        self._settings_page = self._settings_pages["System"]
        group_header(self._settings_page, "🚀 System & Background Behavior")
        sec3_card = create_card(self._settings_page)

        # Run on Startup
        row_startup = ctk.CTkFrame(sec3_card, fg_color="transparent")
        row_startup.pack(fill="x", padx=16, pady=(12, 4))

        startup_left = ctk.CTkFrame(row_startup, fg_color="transparent")
        startup_left.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            startup_left,
            text="Launch on Windows Startup",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w")

        ctk.CTkLabel(
            startup_left,
            text="Automatically starts monitoring when your computer boots.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w")

        self.set_startup_switch = ctk.CTkSwitch(
            row_startup,
            text="",
            width=38,
            command=self._on_startup_toggle,
            progress_color=COLOR_BLUE
        )
        if self.config.get("auto_start", False):
            self.set_startup_switch.select()
        else:
            self.set_startup_switch.deselect()
        self.set_startup_switch.pack(side="right")

        # Separator
        card_separator(sec3_card)

        # Start Minimized Setting
        row_minimized = ctk.CTkFrame(sec3_card, fg_color="transparent")
        row_minimized.pack(fill="x", padx=16, pady=(10, 4))

        min_left = ctk.CTkFrame(row_minimized, fg_color="transparent")
        min_left.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            min_left,
            text="Start Minimized to System Tray",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w")

        ctk.CTkLabel(
            min_left,
            text="Manual launches open straight to the tray. (Windows startup always does.)",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w")

        self.set_minimized_switch = ctk.CTkSwitch(
            row_minimized,
            text="",
            width=38,
            command=self._on_start_minimized_toggle,
            progress_color=COLOR_BLUE
        )
        if self.config.get("start_minimized", False):
            self.set_minimized_switch.select()
        else:
            self.set_minimized_switch.deselect()
        self.set_minimized_switch.pack(side="right")

        # Separator
        card_separator(sec3_card)

        # Polling Frequency Setting
        row_interval = ctk.CTkFrame(sec3_card, fg_color="transparent")
        row_interval.pack(fill="x", padx=16, pady=(10, 12))

        ctk.CTkLabel(
            row_interval,
            text="Sensor Polling Frequency",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w")

        ctk.CTkLabel(
            row_interval,
            text="How frequently battery level is checked (5s recommended):",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w", pady=(1, 6))

        current_interval = f"{self.config.get('check_interval_seconds', 5)}s"
        interval_options = ["2s", "3s", "5s", "10s", "15s", "30s"]
        self.set_interval_seg = ctk.CTkSegmentedButton(
            row_interval,
            values=interval_options,
            command=self._on_interval_change,
            selected_color=COLOR_BLUE,
            selected_hover_color="#0284c7",
            unselected_color="#313244",
            unselected_hover_color="#45475a",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=30
        )
        self.set_interval_seg.set(current_interval if current_interval in interval_options else "5s")
        self.set_interval_seg.pack(fill="x")

        # --- PAGE "Battery": HARDWARE & PERSONALIZATION ---
        self._settings_page = self._settings_pages["Battery"]
        group_header(self._settings_page, "💻 Hardware & Display Label")
        sec4_card = create_card(self._settings_page)

        row_name = ctk.CTkFrame(sec4_card, fg_color="transparent")
        row_name.pack(fill="x", padx=16, pady=(12, 12))

        ctk.CTkLabel(
            row_name,
            text="Battery Display Name",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w")

        ctk.CTkLabel(
            row_name,
            text="Personalize the battery name label shown on the dashboard:",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w", pady=(1, 8))

        entry_box = ctk.CTkFrame(row_name, fg_color="transparent")
        entry_box.pack(fill="x")

        self.set_name_entry = ctk.CTkEntry(
            entry_box,
            fg_color="#313244",
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_PRIMARY,
            height=34
        )
        self.set_name_entry.insert(0, self.config.get("battery_name"))
        self.set_name_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.set_name_entry.bind("<Return>", lambda _e: self._on_save_battery_name())

        self.save_name_btn = ctk.CTkButton(
            entry_box,
            text="Save Name",
            command=self._on_save_battery_name,
            fg_color=COLOR_BLUE,
            hover_color="#0284c7",
            text_color="#ffffff",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            width=90,
            height=34
        )
        self.save_name_btn.pack(side="right")

        self.name_feedback_lbl = ctk.CTkLabel(
            row_name,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_GREEN
        )
        self.name_feedback_lbl.pack(anchor="w", pady=(4, 0))

        # --- SECTION: BATTERY HEALTH ---
        group_header(self._settings_page, "🩺 Battery Health")
        health_card = create_card(self._settings_page)

        health_top = ctk.CTkFrame(health_card, fg_color="transparent")
        health_top.pack(fill="x", padx=16, pady=(12, 4))

        self.health_pct_lbl = ctk.CTkLabel(
            health_top,
            text="--%",
            font=ctk.CTkFont(family="Segoe UI", size=30, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        )
        self.health_pct_lbl.pack(side="left")

        health_right = ctk.CTkFrame(health_top, fg_color="transparent")
        health_right.pack(side="left", padx=(14, 0))

        self.health_rating_lbl = ctk.CTkLabel(
            health_right,
            text="Reading battery report...",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_BLUE
        )
        self.health_rating_lbl.pack(anchor="w")

        ctk.CTkLabel(
            health_right,
            text="Full-charge capacity compared with the original design",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        ).pack(anchor="w")

        self.health_bar = ctk.CTkProgressBar(
            health_card, height=10, corner_radius=5,
            fg_color="#313244", progress_color=COLOR_BLUE
        )
        self.health_bar.set(0)
        self.health_bar.pack(fill="x", padx=16, pady=(6, 8))

        self._health_detail_lbls = {}
        for key, label in (
            ("design", "Design capacity"),
            ("full", "Full-charge capacity"),
            ("cycles", "Charge cycles"),
            ("chemistry", "Chemistry"),
            ("maker", "Manufacturer / model"),
        ):
            row = ctk.CTkFrame(health_card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=1)
            ctk.CTkLabel(
                row, text=label,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color=COLOR_TEXT_MUTED
            ).pack(side="left")
            val = ctk.CTkLabel(
                row, text="--",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=COLOR_TEXT_PRIMARY
            )
            val.pack(side="right")
            self._health_detail_lbls[key] = val

        health_foot = ctk.CTkFrame(health_card, fg_color="transparent")
        health_foot.pack(fill="x", padx=16, pady=(8, 12))

        self.health_refresh_btn = ctk.CTkButton(
            health_foot,
            text="Refresh",
            command=self._refresh_battery_health,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            width=90,
            height=28
        )
        self.health_refresh_btn.pack(side="left")

        self.health_note_lbl = ctk.CTkLabel(
            health_foot,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_TEXT_MUTED
        )
        self.health_note_lbl.pack(side="left", padx=10)

        self._refresh_battery_health()

        # --- PAGE "System" (continued): MAINTENANCE & DEFAULTS ---
        self._settings_page = self._settings_pages["System"]
        group_header(self._settings_page, "🔄 Maintenance & Data")
        sec5_card = create_card(self._settings_page)

        maint_box = ctk.CTkFrame(sec5_card, fg_color="transparent")
        maint_box.pack(fill="x", padx=16, pady=12)

        maint_btns = ctk.CTkFrame(maint_box, fg_color="transparent")
        maint_btns.pack(fill="x")

        ctk.CTkButton(
            maint_btns,
            text="Open settings.json",
            command=self._open_settings_json,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=11)
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))

        ctk.CTkButton(
            maint_btns,
            text="Reset to Factory Defaults",
            command=self._on_reset_defaults,
            fg_color="#450a0a",
            hover_color="#7f1d1d",
            text_color=COLOR_RED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold")
        ).pack(side="left", expand=True, fill="x", padx=(6, 0))

        self.reset_feedback_lbl = ctk.CTkLabel(
            maint_box,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_GREEN
        )
        self.reset_feedback_lbl.pack(anchor="w", pady=(6, 0))

        self.show_page(SETTINGS_PAGES[0])

    def show_page(self, name: str):
        """Switch the visible Settings sub-tab."""
        for page_name, page in self._settings_pages.items():
            if page_name != name:
                page.pack_forget()
        self._settings_pages[name].pack(fill="both", expand=True)
        self.settings_tab_seg.set(name)

    # =========================================================================
    # CHANGES PUSHED IN BY THE WINDOW
    # =========================================================================
    def set_threshold(self, kind: str, value: int):
        """Show a threshold value ("low" or "high") without triggering a change."""
        if kind == "low":
            self.set_low_slider.set(value)
            self.set_low_val_lbl.configure(text=f"{value}%")
        else:
            self.set_high_slider.set(value)
            self.set_high_val_lbl.configure(text=f"{value}%")

    def refresh_from_config(self):
        """Re-read every control from the settings (after a reset to defaults)."""
        self.set_threshold("low", self.config.get("low_threshold", 10))
        self.set_threshold("high", self.config.get("high_threshold", 90))
        for switch, key in (
            (self.set_low_switch, "low_alert_enabled"),
            (self.set_high_switch, "high_alert_enabled"),
            (self.set_sound_switch, "sound_enabled"),
            (self.set_startup_switch, "auto_start"),
            (self.set_minimized_switch, "start_minimized"),
        ):
            if self.config.get(key):
                switch.select()
            else:
                switch.deselect()

        vol = self.config.get("sound_volume", 70)
        self.set_volume_slider.set(vol)
        self.set_volume_val_lbl.configure(text=f"{vol}%")
        self.set_snooze_seg.set(f"{self.config.get('snooze_minutes', 10)}m")
        self.set_interval_seg.set(f"{self.config.get('check_interval_seconds', 5)}s")
        self.set_name_entry.delete(0, tk.END)
        self.set_name_entry.insert(0, self.config.get("battery_name"))

    # =========================================================================
    # USER INPUT
    # =========================================================================
    def _on_low_slider(self, val):
        self.on_threshold_change("low", int(round(val)))

    def _on_high_slider(self, val):
        self.on_threshold_change("high", int(round(val)))

    def _on_low_switch_toggle(self):
        val = bool(self.set_low_switch.get())
        self.config.set("low_alert_enabled", val)
        self.sound_manager.play_button_click()

    def _on_high_switch_toggle(self):
        val = bool(self.set_high_switch.get())
        self.config.set("high_alert_enabled", val)
        self.sound_manager.play_button_click()

    def _on_sound_toggle(self):
        val = bool(self.set_sound_switch.get())
        self.config.set("sound_enabled", val)
        self.sound_manager.play_button_click()
    def _refresh_battery_health(self):
        """Read the Windows battery report in a background thread (it takes a few seconds)."""
        if self._health_loading:
            return
        self._health_loading = True
        self.health_refresh_btn.configure(state="disabled")
        self.health_note_lbl.configure(text="Reading battery report...")

        def _worker():
            result = read_battery_health()
            try:
                self.after(0, self._apply_battery_health, result)
            except Exception:
                log.debug("Window closed before battery health arrived", exc_info=True)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_battery_health(self, health):
        self._health_loading = False
        try:
            self.health_refresh_btn.configure(state="normal")
            lbls = self._health_detail_lbls
            if health is None:
                self.health_pct_lbl.configure(text="--%", text_color=COLOR_TEXT_MUTED)
                self.health_rating_lbl.configure(text="Health data unavailable", text_color=COLOR_TEXT_MUTED)
                self.health_bar.set(0)
                for lbl in lbls.values():
                    lbl.configure(text="--")
                self.health_note_lbl.configure(text="No battery found or report failed.")
                return

            pct = health.health_percent
            if pct >= 80:
                color = COLOR_GREEN
            elif pct >= 60:
                color = COLOR_ORANGE
            else:
                color = COLOR_RED
            self.health_pct_lbl.configure(text=f"{pct:.0f}%", text_color=color)
            self.health_rating_lbl.configure(text=health.rating, text_color=color)
            self.health_bar.configure(progress_color=color)
            self.health_bar.set(pct / 100.0)
            lbls["design"].configure(text=f"{health.design_mwh:,} mWh")
            lbls["full"].configure(text=f"{health.full_mwh:,} mWh")
            lbls["cycles"].configure(
                text=str(health.cycle_count) if health.cycle_count else "Not reported"
            )
            lbls["chemistry"].configure(text=health.chemistry or "--")
            maker = " ".join(p for p in (health.manufacturer, health.battery_id) if p)
            lbls["maker"].configure(text=maker or "--")
            self.health_note_lbl.configure(text="Updated " + time.strftime("%H:%M"))
        except Exception:
            log.exception("Error showing battery health")
    def _on_volume_change(self, val):
        val_int = int(round(val))
        self.set_volume_val_lbl.configure(text=f"{val_int}%")
        self.config.set("sound_volume", val_int)

    def _on_startup_toggle(self):
        val = bool(self.set_startup_switch.get())
        success = self.config.set_startup(val)
        if not success:
            if val:
                self.set_startup_switch.deselect()
            else:
                self.set_startup_switch.select()
        self.sound_manager.play_button_click()

    def _on_start_minimized_toggle(self):
        val = bool(self.set_minimized_switch.get())
        self.config.set("start_minimized", val)
        self.sound_manager.play_button_click()

    def _on_snooze_change(self, val_str: str):
        try:
            mins = int(val_str.replace("m", ""))
            self.config.set("snooze_minutes", mins)
        except ValueError:
            log.warning("Ignored invalid snooze value %r", val_str)
        self.sound_manager.play_button_click()

    def _on_interval_change(self, val_str: str):
        try:
            secs = int(val_str.replace("s", ""))
            self.config.set("check_interval_seconds", secs)
        except ValueError:
            log.warning("Ignored invalid polling interval %r", val_str)
        self.sound_manager.play_button_click()

    def _on_save_battery_name(self):
        name = self.set_name_entry.get().strip()
        if name:
            self.config.set("battery_name", name)
            self.on_battery_name_changed(name)
            self.name_feedback_lbl.configure(text="✓ Battery name saved successfully!", text_color=COLOR_GREEN)
            self.after(3000, lambda: self.name_feedback_lbl.configure(text=""))
            self.sound_manager.play_button_click()

    def _open_settings_json(self):
        try:
            from config import SETTINGS_FILE
            self.config.flush()  # make sure the file shows the latest values
            os.startfile(SETTINGS_FILE)
        except OSError:
            log.exception("Could not open settings file")

    def _on_reset_defaults(self):
        """Restore all settings to defaults (after confirming) and refresh every control."""
        if not messagebox.askyesno(
            "Reset to Factory Defaults",
            "Reset all settings (thresholds, sound, startup, snooze, battery name) to their defaults?",
            parent=self
        ):
            return
        self.config.reset_to_defaults()
        self.refresh_from_config()
        self.on_settings_reset()  # let the window refresh the master switch and dashboard
        self.reset_feedback_lbl.configure(text="✓ All settings have been reset to factory defaults!", text_color=COLOR_GREEN)
        self.after(3500, lambda: self.reset_feedback_lbl.configure(text=""))
        self.sound_manager.play_button_click()
