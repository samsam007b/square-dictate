"""Transcription engine — MLX-Whisper local inference on Apple Silicon."""

from dataclasses import dataclass
from typing import List

import numpy as np

from .constants import SAMPLE_RATE


@dataclass
class TranscriptionSegment:
    text: str
    start: float  # seconds
    end: float    # seconds


@dataclass
class TranscriptionResult:
    text: str
    segments: List[TranscriptionSegment]


class Transcriber:
    """MLX-Whisper local inference on Apple Silicon."""

    def __init__(self, model_repo: str, language: str = "fr"):
        self._model_repo = model_repo
        self._language = language
        self._loaded = False

    def preload(self) -> None:
        """Download and warm-up the model. Call from a background thread."""
        import mlx_whisper

        dummy = np.zeros(SAMPLE_RATE, dtype=np.float32)
        mlx_whisper.transcribe(
            dummy,
            path_or_hf_repo=self._model_repo,
            language=self._language,
            task="transcribe",
        )
        self._loaded = True

    def transcribe_with_segments(self, audio: np.ndarray) -> TranscriptionResult:
        """Transcribe audio locally via MLX-Whisper."""
        import mlx_whisper

        result = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self._model_repo,
            language=self._language,
            task="transcribe",
            condition_on_previous_text=False,
            compression_ratio_threshold=2.4,
            no_speech_threshold=0.6,
        )

        text = result.get("text", "").strip()
        segments = []
        for seg in result.get("segments", []):
            segments.append(TranscriptionSegment(
                text=seg.get("text", "").strip(),
                start=seg.get("start", 0),
                end=seg.get("end", 0),
            ))

        return TranscriptionResult(text=text, segments=segments)

    def transcribe_file(self, path: str) -> TranscriptionResult:
        """Transcribe an audio file (wav, mp3, m4a, flac…) via MLX-Whisper.
        mlx_whisper accepts file paths directly and handles format conversion."""
        import mlx_whisper

        result = mlx_whisper.transcribe(
            path,
            path_or_hf_repo=self._model_repo,
            language=self._language,
            task="transcribe",
            condition_on_previous_text=False,
            compression_ratio_threshold=2.4,
            no_speech_threshold=0.6,
        )

        text = result.get("text", "").strip()
        segments = []
        for seg in result.get("segments", []):
            segments.append(TranscriptionSegment(
                text=seg.get("text", "").strip(),
                start=seg.get("start", 0),
                end=seg.get("end", 0),
            ))

        return TranscriptionResult(text=text, segments=segments)

    def set_language(self, language: str) -> None:
        """Switch language on the fly."""
        self._language = language

    @property
    def is_loaded(self) -> bool:
        return self._loaded
