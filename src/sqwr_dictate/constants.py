"""Shared constants for sqwr-dictate."""

import os

# Audio settings (Whisper expects 16kHz mono float32)
SAMPLE_RATE = 16000
CHANNELS = 1
AUDIO_DTYPE = "float32"
CHUNK_SIZE = 1024  # ~64ms at 16kHz

# Recording constraints
MIN_RECORDING_DURATION = 0.3  # seconds — skip if shorter to avoid hallucinations
CHUNK_INTERVAL = 90           # seconds — auto-paste every N seconds during long recordings

# Default model (MLX-native, multilingual, good balance quality/RAM)
DEFAULT_MODEL = "mlx-community/whisper-large-v3-turbo"

# Available models (for settings UI) — name: (repo, approx RAM, description)
AVAILABLE_MODELS = {
    "tiny": ("mlx-community/whisper-tiny", "~80 MB", "Rapide, qualite basique"),
    "small": ("mlx-community/whisper-small", "~500 MB", "Bon compromis"),
    "distil-large-v3": ("mlx-community/distil-whisper-large-v3", "~1 GB", "Rapide + haute qualite"),
    "large-v3-turbo": ("mlx-community/whisper-large-v3-turbo", "~1.5 GB", "Meilleure qualite"),
}

# Default settings
DEFAULT_LANGUAGE = "fr"
DEFAULT_HOTKEY_MODIFIER = "ctrl"
DEFAULT_HOTKEY_KEY = "space"

# Config paths
CONFIG_DIR = os.path.expanduser("~/.config/sqwr-dictate")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# macOS virtual key codes
KEY_CODES = {
    "space": 0x31,
    "return": 0x24,
    "tab": 0x30,
    "escape": 0x35,
    "f1": 0x7A,
    "f2": 0x78,
    "f3": 0x63,
    "f4": 0x76,
    "f5": 0x60,
}

# Modifier flag masks (from Quartz/CGEvent)
MODIFIER_FLAGS = {
    "ctrl": 1 << 18,    # kCGEventFlagMaskControl
    "alt": 1 << 19,     # kCGEventFlagMaskAlternate
    "cmd": 1 << 20,     # kCGEventFlagMaskCommand
    "shift": 1 << 17,   # kCGEventFlagMaskShift
}
