"""Global hotkey: Right Option (primary) + Left Option (secondary language).

Two modes per key:
  1. Hold       → records while held, transcribes on release
  2. Double-tap → starts hands-free recording, single tap to stop

Right Option = primary language (e.g. French)
Left  Option = secondary language (e.g. English)
"""

import time
from AppKit import NSEvent, NSFlagsChangedMask

# Key codes
_RIGHT_OPTION_KEYCODE = 0x3D  # 61
_LEFT_OPTION_KEYCODE = 0x3A   # 58

# Option/Alt modifier flag
_OPTION_FLAG = 0x80000  # NSEventModifierFlagOption (1 << 19)

# Timing thresholds
_HOLD_THRESHOLD = 0.3      # seconds — shorter press = quick tap
_DOUBLE_TAP_WINDOW = 0.4   # seconds — max gap between two taps for double-tap


class HotkeyManager:
    """Detects Right/Left Option key: hold-to-record + double-tap to toggle."""

    def __init__(self, on_activate, on_deactivate, primary_language="fr", secondary_language="en"):
        """
        on_activate(language: str) — called when recording should start
        on_deactivate()            — called when recording should stop
        """
        self._on_activate = on_activate
        self._on_deactivate = on_deactivate
        self._primary_language = primary_language
        self._secondary_language = secondary_language
        self._monitors = []

        # Per-key state
        self._keys = {
            _RIGHT_OPTION_KEYCODE: _KeyState("right_option", primary_language),
            _LEFT_OPTION_KEYCODE: _KeyState("left_option", secondary_language),
        }
        self._active_key = None  # which key is currently recording

    def set_languages(self, primary: str, secondary: str):
        self._primary_language = primary
        self._secondary_language = secondary
        self._keys[_RIGHT_OPTION_KEYCODE].language = primary
        self._keys[_LEFT_OPTION_KEYCODE].language = secondary

    def start(self) -> None:
        """Register global event monitors. MUST be called from the main thread."""
        m1 = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSFlagsChangedMask, self._handle_flags_event
        )
        if m1:
            self._monitors.append(m1)
            print(f"[sqwr] hotkey: Right Option ({self._primary_language.upper()}) + Left Option ({self._secondary_language.upper()}) registered OK")
        else:
            print("[sqwr] hotkey: ERREUR — monitor non enregistré. Vérifier Réglages Système > Confidentialité > Accessibilité")

    def stop(self) -> None:
        """Unregister all global event monitors."""
        for m in self._monitors:
            NSEvent.removeMonitor_(m)
        self._monitors.clear()

    def _handle_flags_event(self, event) -> None:
        flags = event.modifierFlags()
        key_code = event.keyCode()
        option_now = bool(flags & _OPTION_FLAG)

        key_state = self._keys.get(key_code)
        if key_state is None:
            return

        if option_now and not key_state.held:
            self._on_key_down(key_state)
        elif not option_now and key_state.held:
            self._on_key_up(key_state)

        key_state.held = option_now

    def _on_key_down(self, ks: '_KeyState') -> None:
        now = time.time()
        print(f"[sqwr] hotkey: {ks.name} key_down, active={self._active_key}")

        # Ignore if another key is already recording
        if self._active_key is not None and self._active_key != ks.name:
            return

        if ks.state == "idle":
            ks.press_time = now
            self._on_activate(ks.language)
            ks.state = "recording_hold"
            self._active_key = ks.name

        elif ks.state == "recording_toggle":
            ks.press_time = now

    def _on_key_up(self, ks: '_KeyState') -> None:
        now = time.time()
        hold_duration = now - ks.press_time
        print(f"[sqwr] hotkey: {ks.name} key_up, state={ks.state}, hold={hold_duration:.2f}s")

        if ks.state == "recording_hold":
            if hold_duration >= _HOLD_THRESHOLD:
                self._on_deactivate()
                ks.state = "idle"
                self._active_key = None
            else:
                if (now - ks.last_quick_tap) < _DOUBLE_TAP_WINDOW:
                    print(f"[sqwr] hotkey: DOUBLE-TAP {ks.name} — toggle mode ON")
                    ks.state = "recording_toggle"
                else:
                    self._on_deactivate()
                    ks.last_quick_tap = now
                    ks.state = "idle"
                    self._active_key = None

        elif ks.state == "recording_toggle":
            print(f"[sqwr] hotkey: {ks.name} toggle mode OFF — transcribing")
            self._on_deactivate()
            ks.state = "idle"
            self._active_key = None
            ks.last_quick_tap = 0.0


class _KeyState:
    """Per-key tracking state."""
    def __init__(self, name: str, language: str):
        self.name = name
        self.language = language
        self.state = "idle"  # "idle", "recording_hold", "recording_toggle"
        self.press_time = 0.0
        self.last_quick_tap = 0.0
        self.held = False
