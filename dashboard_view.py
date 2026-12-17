"""
Dashboard page of the Battery Reminder window: live battery card, Battery Life
estimates, quick threshold sliders and action buttons.

It is a self-contained frame. Anything that affects other parts of the window
(changing a threshold, opening Settings, hiding to the tray) goes out through the
callbacks given to __init__; the window pushes changes back in with set_threshold(),
set_battery_name() and refresh_from_config().
"""

import logging
from typing import Callable

import customtkinter as ctk

from battery_life import DrainTracker, estimate_life
from battery_monitor import BatteryInfo
from ui_theme import (
    COLOR_BLUE, COLOR_BORDER, COLOR_CARD, COLOR_GREEN, COLOR_RED,
    COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, level_color,
)

log = logging.getLogger("ui.dashboard")


class DashboardView(ctk.CTkFrame):
    def __init__(
        self,
        master,
        config,
        on_threshold_change: Callable[[str, int], None],
        on_trigger_test_alert: Callable[[str], None],
        on_show_settings: Callable[[], None],
        on_hide_to_tray: Callable[[], None],
    ):
        super().__init__(master, fg_color="transparent")
        self.config = config
        self.on_threshold_change = on_threshold_change  # ("low" | "high", percent)
        self.on_trigger_test_alert = on_trigger_test_alert
        self.on_show_settings = on_show_settings
        self.on_hide_to_tray = on_hide_to_tray
        self._drain = DrainTracker()
        self._build()

    def _build(self):
        # --- HERO BATTERY CARD ---
        self.hero_card = ctk.CTkFrame(
            self,
            fg_color=COLOR_CARD,
            corner_radius=16,
            border_width=1,
            border_color=COLOR_BORDER
        )
        self.hero_card.pack(fill="x", pady=(4, 10))

        inner = ctk.CTkFrame(self.hero_card, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=18)

        # Device name & power state badge
        top_row = ctk.CTkFrame(inner, fg_color="transparent")
        top_row.pack(fill="x", pady=(0, 10))

        self.battery_name_lbl = ctk.CTkLabel(
            top_row,
            text=self.config.get("battery_name"),
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_TEXT_MUTED
        )
        self.battery_name_lbl.pack(side="left")

        self.power_badge = ctk.CTkLabel(
            top_row,
            text="Reading sensors...",
            corner_radius=8,
            fg_color="#313244",
            text_color=COLOR_TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            padx=10,
            pady=3
        )
        self.power_badge.pack(side="right")

        # Big percentage readout & description
        center_row = ctk.CTkFrame(inner, fg_color="transparent")
        center_row.pack(fill="x", pady=4)

        self.percent_big_lbl = ctk.CTkLabel(
            center_row,
            text="--%",
            font=ctk.CTkFont(family="Segoe UI", size=56, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        )
        self.percent_big_lbl.pack(side="left", padx=(4, 16))

        stats_box = ctk.CTkFrame(center_row, fg_color="transparent")
        stats_box.pack(side="left", fill="both", expand=True)

        self.status_detail_lbl = ctk.CTkLabel(
            stats_box,
            text="Initializing battery monitor...",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=COLOR_BLUE,
            anchor="w"
        )
        self.status_detail_lbl.pack(anchor="w")

        self.time_detail_lbl = ctk.CTkLabel(
            stats_box,
            text="Estimating charge time...",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLOR_TEXT_MUTED,
            anchor="w"
        )
        self.time_detail_lbl.pack(anchor="w", pady=(2, 0))

        # Battery Gauge Bar
        self.progress_bar = ctk.CTkProgressBar(
            inner,
            height=14,
            corner_radius=7,
            fg_color="#313244",
            progress_color=COLOR_BLUE
        )
        self.progress_bar.set(0.5)
        self.progress_bar.pack(fill="x", pady=(14, 4))

        # --- BATTERY LIFE SECTION ---
        life_card = ctk.CTkFrame(
            self,
            fg_color=COLOR_CARD,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER
        )
        life_card.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(
            life_card,
            text="⏳  Battery Life",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_BLUE
        ).pack(anchor="w", padx=16, pady=(12, 4))

        tiles = ctk.CTkFrame(life_card, fg_color="transparent")
        tiles.pack(fill="x", padx=10, pady=(0, 12))
        for col in range(3):
            tiles.grid_columnconfigure(col, weight=1, uniform="life")

        def _make_tile(col, title):
            tile = ctk.CTkFrame(tiles, fg_color="#1e1e2e", corner_radius=10)
            tile.grid(row=0, column=col, sticky="nsew", padx=4)
            ctk.CTkLabel(
                tile, text=title,
                font=ctk.CTkFont(family="Segoe UI", size=10),
                text_color=COLOR_TEXT_MUTED
            ).pack(pady=(8, 0))
            value = ctk.CTkLabel(
                tile, text="--",
                font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
                text_color=COLOR_TEXT_PRIMARY
            )
            value.pack()
            note = ctk.CTkLabel(
                tile, text="",
                font=ctk.CTkFont(family="Segoe UI", size=10),
                text_color=COLOR_TEXT_MUTED
            )
            note.pack(pady=(0, 8))
            return value, note

        self.life_remaining_val, self.life_remaining_note = _make_tile(0, "TIME REMAINING")
        self.life_to_low_val, self.life_to_low_note = _make_tile(1, "UNTIL LOW ALERT")
        self.life_full_val, self.life_full_note = _make_tile(2, "FULL-CHARGE LIFE")

        # --- QUICK SUMMARY CARDS ---
        summary_container = ctk.CTkFrame(self, fg_color="transparent")
        summary_container.pack(fill="x", pady=6)

        # Low Alert Card
        low_card = ctk.CTkFrame(
            summary_container,
            fg_color=COLOR_CARD,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER
        )
        low_card.pack(fill="x", pady=4)

        low_inner = ctk.CTkFrame(low_card, fg_color="transparent")
        low_inner.pack(fill="x", padx=16, pady=12)

        low_top = ctk.CTkFrame(low_inner, fg_color="transparent")
        low_top.pack(fill="x")

        ctk.CTkLabel(
            low_top,
            text="⚠️  Low Battery Alert Threshold",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_RED
        ).pack(side="left")

        self.dash_low_val_lbl = ctk.CTkLabel(
            low_top,
            text=f"{self.config.get('low_threshold', 10)}%",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_RED
        )
        self.dash_low_val_lbl.pack(side="right")

        self.dash_low_slider = ctk.CTkSlider(
            low_inner,
            from_=5,
            to=40,
            number_of_steps=35,
            command=self._on_low_slider,
            progress_color=COLOR_RED,
            button_color=COLOR_RED,
            button_hover_color="#b91c1c"
        )
        self.dash_low_slider.set(self.config.get("low_threshold", 10))
        self.dash_low_slider.pack(fill="x", pady=(8, 2))

        # High Alert Card
        high_card = ctk.CTkFrame(
            summary_container,
            fg_color=COLOR_CARD,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER
        )
        high_card.pack(fill="x", pady=4)

        high_inner = ctk.CTkFrame(high_card, fg_color="transparent")
        high_inner.pack(fill="x", padx=16, pady=12)

        high_top = ctk.CTkFrame(high_inner, fg_color="transparent")
        high_top.pack(fill="x")

        ctk.CTkLabel(
            high_top,
            text="⚡  High Battery / Full Alert Threshold",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_GREEN
        ).pack(side="left")

        self.dash_high_val_lbl = ctk.CTkLabel(
            high_top,
            text=f"{self.config.get('high_threshold', 90)}%",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=COLOR_GREEN
        )
        self.dash_high_val_lbl.pack(side="right")

        self.dash_high_slider = ctk.CTkSlider(
            high_inner,
            from_=60,
            to=100,
            number_of_steps=40,
            command=self._on_high_slider,
            progress_color=COLOR_GREEN,
            button_color=COLOR_GREEN,
            button_hover_color="#047857"
        )
        self.dash_high_slider.set(self.config.get("high_threshold", 90))
        self.dash_high_slider.pack(fill="x", pady=(8, 2))

        # --- DASHBOARD ACTION BUTTONS ---
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.pack(fill="x", pady=(12, 0))

        low_t = self.config.get("low_threshold", 10)
        self.test_low_btn = ctk.CTkButton(
            actions,
            text=f"Test {low_t}% Alert",
            command=lambda: self.on_trigger_test_alert("LOW"),
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_RED,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=34,
            corner_radius=8
        )
        self.test_low_btn.pack(side="left", expand=True, fill="x", padx=(0, 4))

        high_t = self.config.get("high_threshold", 90)
        self.test_high_btn = ctk.CTkButton(
            actions,
            text=f"Test {high_t}% Alert",
            command=lambda: self.on_trigger_test_alert("HIGH"),
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_GREEN,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=34,
            corner_radius=8
        )
        self.test_high_btn.pack(side="left", expand=True, fill="x", padx=4)

        open_settings_btn = ctk.CTkButton(
            actions,
            text="⚙️ All Settings",
            command=self.on_show_settings,
            fg_color="#313244",
            hover_color="#45475a",
            text_color=COLOR_BLUE,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            height=34,
            corner_radius=8
        )
        open_settings_btn.pack(side="left", expand=True, fill="x", padx=(4, 0))

        # Bottom row: Minimize to Tray button
        ctk.CTkButton(
            self,
            text="Minimize to System Tray",
            command=self.on_hide_to_tray,
            fg_color="#181825",
            hover_color="#313244",
            text_color=COLOR_TEXT_MUTED,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            height=28,
            corner_radius=6
        ).pack(fill="x", pady=(10, 0))

    # =========================================================================
    # CHANGES PUSHED IN BY THE WINDOW
    # =========================================================================
    def set_threshold(self, kind: str, value: int):
        """Show a threshold value ("low" or "high") without triggering a change."""
        if kind == "low":
            self.dash_low_slider.set(value)
            self.dash_low_val_lbl.configure(text=f"{value}%")
            self.test_low_btn.configure(text=f"Test {value}% Alert")
        else:
            self.dash_high_slider.set(value)
            self.dash_high_val_lbl.configure(text=f"{value}%")
            self.test_high_btn.configure(text=f"Test {value}% Alert")

    def set_battery_name(self, name: str):
        self.battery_name_lbl.configure(text=name)

    def refresh_from_config(self):
        """Re-read every value this page shows (after a reset to defaults)."""
        self.set_threshold("low", self.config.get("low_threshold", 10))
        self.set_threshold("high", self.config.get("high_threshold", 90))
        self.set_battery_name(self.config.get("battery_name"))

    # =========================================================================
    # USER INPUT
    # =========================================================================
    def _on_low_slider(self, val):
        self.on_threshold_change("low", int(round(val)))

    def _on_high_slider(self, val):
        self.on_threshold_change("high", int(round(val)))

    # =========================================================================
    # LIVE METRICS (call on the UI thread)
    # =========================================================================
    def apply_metrics(self, info: BatteryInfo):
        """Update widgets with latest battery data."""
        try:
            display_name = self.config.get("battery_name", info.battery_name)
            self.battery_name_lbl.configure(text=display_name)
            self.status_detail_lbl.configure(text=info.status_text)
            self.time_detail_lbl.configure(text=info.formatted_time)
            self._show_battery_life(info)

            if not info.has_battery:
                self.percent_big_lbl.configure(text="—")
                self.progress_bar.set(0)
                self.power_badge.configure(
                    text="⚡ NO BATTERY",
                    fg_color="#313244",
                    text_color=COLOR_TEXT_MUTED
                )
                return

            self.percent_big_lbl.configure(text=f"{info.percent}%")

            # Update progress bar
            self.progress_bar.set(max(0.01, min(1.0, info.percent / 100.0)))

            self.progress_bar.configure(progress_color=level_color(info.percent))

            if info.power_plugged:
                self.power_badge.configure(
                    text="⚡ AC CONNECTED",
                    fg_color="#064e3b",
                    text_color=COLOR_GREEN
                )
            else:
                self.power_badge.configure(
                    text="🔋 ON BATTERY",
                    fg_color="#313244",
                    text_color=COLOR_TEXT_PRIMARY
                )
        except Exception:
            log.exception("Error updating dashboard metrics")

    def _show_battery_life(self, info: BatteryInfo):
        """Refresh the Battery Life tiles from the latest reading."""
        self._drain.add(info)
        est = estimate_life(info, self.config.get("low_threshold", 10), self._drain.rate)
        for tile, (val_lbl, note_lbl) in (
            (est.remaining, (self.life_remaining_val, self.life_remaining_note)),
            (est.to_low, (self.life_to_low_val, self.life_to_low_note)),
            (est.full_charge, (self.life_full_val, self.life_full_note)),
        ):
            val_lbl.configure(text=tile.value)
            note_lbl.configure(text=tile.note)
