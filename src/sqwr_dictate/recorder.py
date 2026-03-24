"""Audio capture via sounddevice — records mic to numpy array."""

import threading

import numpy as np
import sounddevice as sd

from .constants import SAMPLE_RATE, CHANNELS, AUDIO_DTYPE, CHUNK_SIZE


class AudioRecorder:
    def __init__(self):
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: bool = False

    def start(self) -> None:
        """Start recording on a background thread."""
        self._error = False
        with self._lock:
            self._chunks = []
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._record, daemon=True)
        self._thread.start()

    def consume(self) -> np.ndarray | None:
        """Atomically extract all accumulated audio and reset the buffer (keeps recording)."""
        with self._lock:
            if not self._chunks:
                return None
            audio = np.concatenate(self._chunks, axis=0).flatten()
            self._chunks = []
            return audio

    def stop(self) -> np.ndarray | None:
        """Stop recording, join thread, return any remaining audio."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        return self.consume()

    @property
    def has_error(self) -> bool:
        return self._error

    def _record(self) -> None:
        """Recording loop — runs on background thread."""
        def callback(indata, frames, time_info, status):
            if status:
                print(f"[sqwr-dictate] audio status: {status}")
            with self._lock:
                self._chunks.append(indata.copy())

        try:
            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=AUDIO_DTYPE,
                blocksize=CHUNK_SIZE,
                callback=callback,
            ):
                self._stop_event.wait()
        except Exception as e:
            self._error = True
            print(f"[sqwr] ERREUR MICRO: {e}")
            print("[sqwr] → Vérifie Réglages Système > Confidentialité > Microphone → active sqwr-dictate")
