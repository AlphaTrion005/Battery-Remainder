"""
Sound effects manager for Battery Reminder alerts.
Uses native Windows audio APIs via winsound in background threads.
"""

import io
import logging
import math
import struct
import threading
import wave
import winsound

log = logging.getLogger("sound")

SAMPLE_RATE = 22050
MAX_AMPLITUDE = 32767 * 0.8  # headroom so 100% volume doesn't clip


def _render_tones(notes, volume: float) -> bytes:
    """Render [(freq_hz, ms)] ((0, ms) = silence) to an in-memory mono 16-bit WAV at the given 0..1 volume."""
    frames = bytearray()
    amp = MAX_AMPLITUDE * volume
    fade = int(SAMPLE_RATE * 0.008)  # 8 ms fade in/out avoids clicks
    for freq, ms in notes:
        n = int(SAMPLE_RATE * ms / 1000)
        for i in range(n):
            if freq <= 0:
                s = 0
            else:
                env = min(1.0, i / fade, (n - 1 - i) / fade) if fade else 1.0
                s = int(amp * env * math.sin(2 * math.pi * freq * i / SAMPLE_RATE))
            frames += struct.pack("<h", s)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(frames))
    return buf.getvalue()


class SoundManager:
    def __init__(self, config=None):
        self.config = config

    def is_sound_enabled(self) -> bool:
        if self.config:
            return self.config.get("sound_enabled", True)
        return True

    def get_volume(self) -> float:
        """Chime volume as 0.0-1.0 (config stores 0-100)."""
        pct = self.config.get("sound_volume", 70) if self.config else 70
        try:
            return max(0.0, min(1.0, float(pct) / 100.0))
        except (TypeError, ValueError):
            return 0.7

    def _play_notes(self, notes, fallback_sound):
        """Play a tone sequence at the configured volume; fall back to a system beep on failure."""
        try:
            volume = self.get_volume()
            if volume <= 0:
                return
            winsound.PlaySound(_render_tones(notes, volume), winsound.SND_MEMORY)
        except Exception:
            log.warning("Chime playback failed; using system beep", exc_info=True)
            try:
                winsound.MessageBeep(fallback_sound)
            except Exception:
                log.warning("System beep also failed", exc_info=True)

    def play_low_battery_chime(self):
        """Play urgent two-tone warning chime for low battery alert."""
        if not self.is_sound_enabled():
            return

        # Urgent descending warning alert
        notes = [(750, 180), (0, 80), (520, 320)]
        threading.Thread(
            target=self._play_notes, args=(notes, winsound.MB_ICONHAND), daemon=True
        ).start()

    def play_high_battery_chime(self):
        """Play pleasant melodic ascending arpeggio for high battery alert."""
        if not self.is_sound_enabled():
            return

        # Pleasant ascending melody (C5, E5, G5)
        notes = [(523, 140), (0, 40), (659, 140), (0, 40), (784, 260)]
        threading.Thread(
            target=self._play_notes, args=(notes, winsound.MB_ICONASTERISK), daemon=True
        ).start()

    def play_button_click(self):
        """Subtle soft click feedback."""
        def _play():
            try:
                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                log.debug("Click sound failed", exc_info=True)

        threading.Thread(target=_play, daemon=True).start()
