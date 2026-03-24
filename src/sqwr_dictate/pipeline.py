"""Orchestrator: record -> VAD trim -> transcribe -> format -> paste at cursor."""

import threading
import time
import traceback

import numpy as np

import re

from .recorder import AudioRecorder
from .formatter import format_segments, format_plain
from .vad import SilenceTrimmer
from .paster import Paster
from .constants import MIN_RECORDING_DURATION, SAMPLE_RATE, CHUNK_INTERVAL

# Common Whisper hallucinations (output on silence/noise)
_HALLUCINATION_PATTERNS = [
    r"(?i)^sous[- ]?titr",
    r"(?i)^merci d'avoir regard",
    r"(?i)^merci de votre",
    r"(?i)^abonnez[- ]vous",
    r"(?i)^music$",
    r"(?i)^\[.*\]$",
    r"(?i)^thank you for watching",
    r"(?i)^thanks for watching",
    r"(?i)^you$",
    r"(?i)^\.+$",
    r"(?i)^♪",
]


class DictationPipeline:
    """Manages the full dictation flow with proper threading."""

    def __init__(self, transcriber, on_state_change, on_transcription=None, dictionary=None):
        self._recorder = AudioRecorder()
        self._transcriber = transcriber
        self._dictionary = dictionary
        self._vad = SilenceTrimmer()
        self._paster = Paster()
        self._on_state_change = on_state_change
        self._on_transcription = on_transcription  # callback(text: str, duration: float)
        self._recording_start: float = 0
        self._is_recording: bool = False
        self._target_app = None  # frontmost app when recording started
        self._transcription_lock = threading.Lock()  # serialize MLX calls
        self._chunk_timer: threading.Timer | None = None

    def start_recording(self, language: str = None) -> None:
        """Called on key-down (main thread). Returns fast."""
        if not self._transcriber.is_loaded:
            print("[sqwr] model not loaded yet, ignoring recording")
            self._on_state_change("loading")
            return
        # Capture the frontmost app NOW — before any sqwr window can steal focus.
        # This is used to re-activate the correct app before pasting the transcription.
        # Exclude sqwr-dictate itself (dashboard open) — pasting into our own window is wrong.
        try:
            from AppKit import NSWorkspace
            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            bundle_id = app.bundleIdentifier() or ""
            if "sqwr" in bundle_id.lower() or "sqwr" in (app.localizedName() or "").lower():
                self._target_app = None
                print("[sqwr] target app: sqwr-dictate (skipped — close dashboard before dictating)")
            else:
                self._target_app = app
                print(f"[sqwr] target app: {app.localizedName()}")
        except Exception:
            self._target_app = None
        if language and hasattr(self._transcriber, 'set_language'):
            self._transcriber.set_language(language)
            print(f"[sqwr] language -> {language}")
        print("[sqwr] start_recording")
        self._on_state_change("recording")
        self._recording_start = time.time()
        self._is_recording = True
        self._recorder.start()
        self._schedule_chunk()

    def transcribe_file(self, path: str) -> None:
        """Transcribe an audio file and paste the result. Returns fast, spawns thread."""
        if not self._transcriber.is_loaded:
            print("[sqwr] model not loaded yet, ignoring file transcription")
            return
        print(f"[sqwr] transcribe_file: {path}")
        self._on_state_change("transcribing")
        threading.Thread(target=self._process_file, args=(path,), daemon=True).start()

    def _process_file(self, path: str) -> None:
        """Transcribe a file on background thread: transcribe -> format -> paste."""
        with self._transcription_lock:
            try:
                print(f"[sqwr] transcribing file: {path}")
                t0 = time.time()
                result = self._transcriber.transcribe_file(path)
                elapsed = time.time() - t0

                if not result.text:
                    print("[sqwr] empty file transcription, skipping")
                    self._on_state_change("idle")
                    return

                cleaned = result.text.strip()
                if any(re.match(p, cleaned) for p in _HALLUCINATION_PATTERNS):
                    print(f"[sqwr] hallucination filtered: '{cleaned}'")
                    self._on_state_change("idle")
                    return

                if result.segments:
                    text = format_segments(result.segments)
                else:
                    text = format_plain(result.text)

                print(f"[sqwr] file transcription ({elapsed:.2f}s): '{text[:100]}'")

                if self._dictionary:
                    original = text
                    text = self._dictionary.apply(text)
                    if text != original:
                        print("[sqwr] dictionary applied")

                duration = result.segments[-1].end if result.segments else 0.0

                if self._on_transcription:
                    self._on_transcription(text, duration)

                print("[sqwr] pasting file transcription...")
                self._paster.paste_text(text)
                print("[sqwr] paste done")

                self._on_state_change("idle")

            except Exception as e:
                print(f"[sqwr] file pipeline error: {e}")
                traceback.print_exc()
                self._on_state_change("error")
                threading.Timer(2.0, lambda: self._on_state_change("idle")).start()

    def stop_recording_and_transcribe(self) -> None:
        """Called on key-up (main thread). Returns fast, spawns transcription thread."""
        self._cancel_chunk()
        if not self._is_recording:
            return  # start_recording was ignored (model not loaded), nothing to stop
        self._is_recording = False
        if not self._transcriber.is_loaded:
            return
        audio = self._recorder.stop()
        duration = time.time() - self._recording_start
        print(f"[sqwr] stop_recording — duration={duration:.2f}s, audio={'OK' if audio is not None else 'None'}")

        # Microphone permission denied — show error
        if self._recorder.has_error:
            print("[sqwr] microphone error — cannot record")
            self._on_state_change("error")
            threading.Timer(3.0, lambda: self._on_state_change("idle")).start()
            return

        if audio is None and duration < MIN_RECORDING_DURATION:
            print("[sqwr] skipped — too short or no audio")
            self._on_state_change("idle")
            return

        if audio is not None:
            print(f"[sqwr] audio shape: {audio.shape}, launching transcription thread")
            self._on_state_change("transcribing")
            threading.Thread(target=self._process, args=(audio, False), daemon=True).start()
        else:
            # All audio was already consumed by auto-chunks; wait for pending transcriptions
            threading.Thread(target=self._wait_idle, daemon=True).start()

    def _schedule_chunk(self) -> None:
        self._chunk_timer = threading.Timer(CHUNK_INTERVAL, self._auto_chunk)
        self._chunk_timer.daemon = True
        self._chunk_timer.start()

    def _cancel_chunk(self) -> None:
        if self._chunk_timer:
            self._chunk_timer.cancel()
            self._chunk_timer = None

    def _auto_chunk(self) -> None:
        """Called every CHUNK_INTERVAL seconds. Transcribes+pastes audio so far, keeps recording."""
        audio = self._recorder.consume()
        if audio is not None and len(audio) >= int(SAMPLE_RATE * MIN_RECORDING_DURATION):
            print(f"[sqwr] auto-chunk: {len(audio)} samples ({len(audio)/SAMPLE_RATE:.1f}s)")
            threading.Thread(target=self._process, args=(audio, True), daemon=True).start()
        self._schedule_chunk()  # schedule next chunk while still recording

    def _wait_idle(self) -> None:
        """Wait for any pending auto-chunk transcriptions, then go idle."""
        with self._transcription_lock:
            self._on_state_change("idle")

    def _process(self, audio: np.ndarray, keep_recording: bool) -> None:
        """Full pipeline on background thread: VAD -> transcribe -> format -> paste.

        keep_recording=True  → intermediate auto-chunk, state stays "recording"
        keep_recording=False → final chunk on key-up, state goes "idle"
        """
        with self._transcription_lock:
            try:
                # Step 1: Trim silence
                trimmed = self._vad.trim(audio, SAMPLE_RATE)
                if trimmed is None or len(trimmed) < int(SAMPLE_RATE * 0.1):
                    print("[sqwr] VAD: no speech detected, skipping")
                    if not keep_recording:
                        self._on_state_change("idle")
                    return
                if len(trimmed) != len(audio):
                    print(f"[sqwr] VAD trimmed: {len(audio)} -> {len(trimmed)} samples")

                # Step 2: Transcribe with segments
                print(f"[sqwr] transcribing {len(trimmed)} samples ({len(trimmed)/SAMPLE_RATE:.1f}s)...")
                t0 = time.time()
                result = self._transcriber.transcribe_with_segments(trimmed)
                elapsed = time.time() - t0

                if not result.text:
                    print("[sqwr] empty transcription, skipping")
                    if not keep_recording:
                        self._on_state_change("idle")
                    return

                # Step 2b: Filter hallucinations
                cleaned = result.text.strip()
                if any(re.match(p, cleaned) for p in _HALLUCINATION_PATTERNS):
                    print(f"[sqwr] hallucination filtered: '{cleaned}'")
                    if not keep_recording:
                        self._on_state_change("idle")
                    return

                # Step 3: Format text (paragraphs from pauses, lists, etc.)
                if result.segments:
                    text = format_segments(result.segments)
                else:
                    text = format_plain(result.text)

                # Auto-chunks: append a space so next chunk starts cleanly after punctuation
                if keep_recording:
                    text = text + " "

                print(f"[sqwr] transcription ({elapsed:.2f}s): '{text[:100]}...' ({len(result.segments)} segments)")

                # Step 4: Apply dictionary replacements
                if self._dictionary:
                    original = text
                    text = self._dictionary.apply(text)
                    if text != original:
                        print(f"[sqwr] dictionary applied")

                # Step 5: Paste FIRST, then notify (overlay/history must not interfere)
                print("[sqwr] pasting...")
                self._paster.paste_text(text, target_app=self._target_app)
                print("[sqwr] paste done")

                # Step 6: Notify (overlay + history) — after paste is complete
                duration = time.time() - self._recording_start
                if self._on_transcription:
                    self._on_transcription(text, duration)

                if not keep_recording:
                    self._on_state_change("idle")

            except Exception as e:
                print(f"[sqwr] pipeline error: {e}")
                traceback.print_exc()
                if not keep_recording:
                    self._on_state_change("error")
                    threading.Timer(2.0, lambda: self._on_state_change("idle")).start()
