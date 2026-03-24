"""Main menubar application — ties everything together."""
# noqa

import os
import signal
import threading

import rumps
from AppKit import NSApplication, NSImage

from .config import load_config
from .dictionary import Dictionary
from .history import DictationHistory
from .hotkey import HotkeyManager
from .main_window import HistoryWindow
from .overlay import TranscriptionOverlay, _on_main_thread
from .permissions import check_accessibility, check_accessibility_deep, check_microphone, request_microphone, reset_and_request_accessibility
from .pipeline import DictationPipeline
from .transcriber import Transcriber

_ICON_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "icons")


class SqwrDictateApp(rumps.App):
    def __init__(self):
        super().__init__(
            name="sqwr-dictate",
            icon=self._icon_path("idle.png"),
            template=True,
            quit_button=None,
        )

        self._config = load_config()
        self._state = "initializing"
        self._history = DictationHistory()
        self._dictionary = Dictionary()

        # Menu items
        self._status_item = rumps.MenuItem("Status: Initializing...")
        self._dashboard_item = rumps.MenuItem("Dashboard", callback=self._show_history)

        self.menu = [
            self._status_item,
            None,
            self._dashboard_item,
            None,
            rumps.MenuItem("Quit", callback=self._quit),
        ]

        # UI components
        self._overlay = TranscriptionOverlay()
        self._main_window = HistoryWindow(
            self._history,
            config=self._config,
            dictionary=self._dictionary,
        )

        # Core engine — local MLX-Whisper on Apple Silicon
        self._transcriber = Transcriber(
            model_repo=self._config.model_repo,
            language=self._config.language,
        )
        self._pipeline = DictationPipeline(
            transcriber=self._transcriber,
            dictionary=self._dictionary,
            on_state_change=self._update_state,
            on_transcription=self._on_transcription,
        )
        self._hotkey = HotkeyManager(
            on_activate=self._pipeline.start_recording,
            on_deactivate=self._pipeline.stop_recording_and_transcribe,
            primary_language=self._config.language,
            secondary_language=self._config.secondary_language,
        )
        self._main_window._on_import_audio = self._pipeline.transcribe_file

    def run(self):
        """Setup before entering the rumps runloop."""
        ns_app = NSApplication.sharedApplication()

        # Set Dock icon
        app_icon_path = self._icon_path("app_icon.png")
        if os.path.exists(app_icon_path):
            icon = NSImage.alloc().initWithContentsOfFile_(app_icon_path)
            if icon:
                ns_app.setApplicationIconImage_(icon)

        # Show in Dock
        ns_app.setActivationPolicy_(0)  # NSApplicationActivationPolicyRegular

        # Handle SIGUSR1 from second instance trying to launch
        signal.signal(signal.SIGUSR1, lambda *_: self._main_window.show())

        self._check_permissions()
        self._hotkey.start()
        threading.Thread(target=self._load_model, daemon=True).start()

        # Open dashboard on startup + inject Dock click handler after rumps starts
        self._startup_timer = rumps.Timer(self._on_startup, 0.5)
        self._startup_timer.start()

        super().run()

    def _on_startup(self, _):
        """Called once after rumps runloop starts."""
        self._startup_timer.stop()
        print("[sqwr] ready")

    def _check_permissions(self) -> None:
        print("[sqwr] checking permissions...")
        ax_trusted = check_accessibility()
        ax_deep = check_accessibility_deep() if ax_trusted else False
        print(f"[sqwr] AXIsProcessTrusted={ax_trusted}, AX API works={ax_deep}")

        if not ax_trusted or not ax_deep:
            print("[sqwr] accessibility broken — resetting TCC and requesting fresh permission")
            reset_and_request_accessibility()
        else:
            print("[sqwr] accessibility OK")

        if not check_microphone():
            print("[sqwr] microphone not authorized — requesting...")
            request_microphone()
        else:
            print("[sqwr] microphone OK")

    def _load_model(self) -> None:
        self._update_state("loading")
        try:
            self._transcriber.preload()
            self._update_state("idle")
        except Exception as e:
            print(f"[sqwr] model load failed: {e}")
            self._update_state("error")
            rumps.notification("sqwr-dictate", "Erreur de chargement", str(e)[:200])

    def _on_transcription(self, text: str, duration: float) -> None:
        """Called when transcription is ready — save to history + show overlay."""
        lang = self._transcriber._language
        self._history.add(text, duration, lang)
        self._overlay.show_result(text)
        # Refresh history window on MAIN THREAD — AppKit is not thread-safe
        _on_main_thread(self._main_window.refresh)

    def _show_history(self, _) -> None:
        """Open the history window."""
        self._main_window.show()

    def _update_state(self, state: str) -> None:
        self._state = state

        icon_map = {
            "idle": "idle.png",
            "recording": "recording.png",
            "transcribing": "transcribing.png",
            "loading": "transcribing.png",
            "error": "error.png",
            "initializing": "idle.png",
        }
        status_map = {
            "idle": "Pret",
            "recording": "Enregistrement...",
            "transcribing": "Transcription...",
            "loading": "Chargement du modele...",
            "error": "Erreur",
            "initializing": "Initialisation...",
        }

        icon = self._icon_path(icon_map.get(state, "idle.png"))
        status_text = f"Status: {status_map.get(state, state)}"

        def _ui_update():
            if os.path.exists(icon):
                self.icon = icon
            self._status_item.title = status_text

        _on_main_thread(_ui_update)

        if state == "recording":
            self._overlay.show_recording()
        elif state == "transcribing":
            self._overlay.show_transcribing()
        elif state == "error":
            self._overlay.show_error()

    def _icon_path(self, name: str) -> str:
        return os.path.join(_ICON_DIR, name)

    def _quit(self, _) -> None:
        self._hotkey.stop()
        rumps.quit_application()
