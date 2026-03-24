"""Voice Activity Detection — removes leading/trailing silence from audio.

Energy-based detection: lightweight, no dependencies beyond numpy.
"""

import numpy as np


class SilenceTrimmer:
    def __init__(self):
        pass

    def trim(self, audio: np.ndarray, sample_rate: int = 16000) -> np.ndarray | None:
        """Remove silence from audio. Returns None if no speech detected."""
        window_ms = 30
        window_size = int(sample_rate * window_ms / 1000)
        num_windows = len(audio) // window_size

        if num_windows == 0:
            return None

        # Calculate RMS energy per window
        energies = np.array([
            np.sqrt(np.mean(audio[i * window_size:(i + 1) * window_size] ** 2))
            for i in range(num_windows)
        ])

        # Adaptive threshold: noise floor + margin
        sorted_e = np.sort(energies)
        noise_floor = np.mean(sorted_e[:max(1, len(sorted_e) // 4)])
        threshold = max(noise_floor * 3, 0.005)

        # Find speech windows
        speech_mask = energies > threshold

        if not np.any(speech_mask):
            return None

        # Find first and last speech window, with padding
        speech_indices = np.where(speech_mask)[0]
        first = max(0, speech_indices[0] - 3)  # 90ms padding before
        last = min(num_windows - 1, speech_indices[-1] + 3)  # 90ms padding after

        start_sample = first * window_size
        end_sample = min((last + 1) * window_size, len(audio))

        trimmed = audio[start_sample:end_sample]
        if len(trimmed) < int(sample_rate * 0.1):
            return None

        return trimmed
