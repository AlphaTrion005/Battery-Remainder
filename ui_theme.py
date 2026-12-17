"""
Shared look-and-feel for the Battery Reminder windows: color tokens and the small
card / header / separator builders used by the dashboard and settings views.
"""

import customtkinter as ctk

# Color tokens (Catppuccin Mocha-inspired dark theme)
COLOR_BG = "#11111b"
COLOR_CARD = "#181825"
COLOR_BORDER = "#313244"
COLOR_TEXT_PRIMARY = "#cdd6f4"
COLOR_TEXT_MUTED = "#9399b2"
COLOR_GREEN = "#10b981"
COLOR_RED = "#ef4444"
COLOR_ORANGE = "#f97316"
COLOR_BLUE = "#38bdf8"


def level_color(percent: int) -> str:
    """Color for a battery level: red (low) -> orange -> blue -> green (high)."""
    if percent <= 15:
        return COLOR_RED
    if percent <= 40:
        return COLOR_ORANGE
    if percent <= 80:
        return COLOR_BLUE
    return COLOR_GREEN


def create_card(parent) -> ctk.CTkFrame:
    """A rounded, bordered card packed full-width into `parent`."""
    card = ctk.CTkFrame(
        parent,
        fg_color=COLOR_CARD,
        corner_radius=14,
        border_width=1,
        border_color=COLOR_BORDER
    )
    card.pack(fill="x", pady=(2, 10))
    return card


def group_header(parent, title: str) -> ctk.CTkLabel:
    """A blue section heading packed into `parent`."""
    lbl = ctk.CTkLabel(
        parent,
        text=title,
        font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        text_color=COLOR_BLUE
    )
    lbl.pack(anchor="w", pady=(8, 4))
    return lbl


def card_separator(card) -> ctk.CTkFrame:
    """A thin horizontal rule between rows of a card."""
    sep = ctk.CTkFrame(card, fg_color=COLOR_BORDER, height=1)
    sep.pack(fill="x", padx=16, pady=2)
    return sep
