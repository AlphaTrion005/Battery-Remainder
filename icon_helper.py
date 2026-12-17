"""
Application Icon and Windows Taskbar branding helper.
Ensures custom app icon exists and registers explicit Windows AppUserModelID
so the app displays its custom logo on the Windows Taskbar instead of the default Python icon.
"""

import ctypes
import logging
import os
import sys
from PIL import Image, ImageDraw

from app_paths import DATA_DIR

log = logging.getLogger("icon")

APP_ID = "Prachethasa.BatteryReminder.App.1.0"
ICON_FILENAME = "app_icon.ico"
ICON_PATH = os.path.join(DATA_DIR, ICON_FILENAME)


def ensure_icon_files():
    """Generate the high-resolution multi-size .ico if it doesn't already exist."""
    if os.path.exists(ICON_PATH):
        return ICON_PATH

    try:
        size = (256, 256)
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # Outer rounded squircle badge
        d.rounded_rectangle([8, 8, 248, 248], radius=56, fill=(24, 24, 37, 255), outline=(56, 189, 248, 255), width=6)

        # Main battery body
        body_x0, body_y0 = 36, 80
        body_x1, body_y1 = 200, 176
        outline_color = (205, 214, 244, 255)
        d.rounded_rectangle([body_x0, body_y0, body_x1, body_y1], radius=24, outline=outline_color, width=10)

        # Terminal cap on right
        d.rounded_rectangle([200, 108, 220, 148], radius=10, fill=outline_color)

        # Emerald green battery fill
        fill_color = (16, 185, 129, 255)
        d.rounded_rectangle([body_x0 + 12, body_y0 + 12, 175, body_y1 - 12], radius=14, fill=fill_color)

        # Golden lightning bolt
        bolt = [
            (130, 48),
            (85, 128),
            (120, 128),
            (110, 208),
            (165, 120),
            (132, 120)
        ]
        # Shadow
        d.polygon([(x + 2, y + 2) for x, y in bolt], fill=(20, 20, 20, 180))
        # Fill
        d.polygon(bolt, fill=(250, 204, 21, 255), outline=(234, 179, 8, 255), width=2)

        # Save multi-size .ico
        img.save(
            ICON_PATH,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        )
    except Exception:
        log.warning("Could not generate app icon", exc_info=True)

    return ICON_PATH


def set_app_user_model_id():
    """Register explicit AppUserModelID with Windows so taskbar displays the custom logo."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            log.warning("Could not set AppUserModelID", exc_info=True)


def apply_window_icon(window):
    """Apply the custom icon to a Tkinter / CustomTkinter window and its Win32 HWND."""
    ensure_icon_files()

    if not os.path.exists(ICON_PATH):
        return

    # 1. Tkinter native iconbitmap
    try:
        window.iconbitmap(ICON_PATH)
    except Exception:
        log.debug("iconbitmap failed", exc_info=True)

    # 2. Direct Win32 WM_SETICON for instant taskbar rendering
    if sys.platform == "win32":
        try:
            window.update_idletasks()
            # Find HWND via window title or get_parent
            hwnd = window.winfo_id()
            # If winfo_id returns child, get the toplevel window
            user32 = ctypes.windll.user32
            toplevel_hwnd = user32.GetAncestor(hwnd, 2)  # GA_ROOT = 2
            if not toplevel_hwnd:
                toplevel_hwnd = hwnd

            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x00000010
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1

            hicon_small = user32.LoadImageW(0, ICON_PATH, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
            hicon_big = user32.LoadImageW(0, ICON_PATH, IMAGE_ICON, 128, 128, LR_LOADFROMFILE)

            if hicon_small:
                user32.SendMessageW(toplevel_hwnd, WM_SETICON, ICON_SMALL, hicon_small)
            if hicon_big:
                user32.SendMessageW(toplevel_hwnd, WM_SETICON, ICON_BIG, hicon_big)
        except Exception:
            log.debug("WM_SETICON failed", exc_info=True)
