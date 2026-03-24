"""Configuration management — JSON file in ~/.config/sqwr-dictate/."""

import json
import os
from dataclasses import dataclass, asdict

from .constants import (
    CONFIG_DIR,
    CONFIG_FILE,
    DEFAULT_HOTKEY_KEY,
    DEFAULT_HOTKEY_MODIFIER,
    DEFAULT_LANGUAGE,
    DEFAULT_MODEL,
)


@dataclass
class Config:
    hotkey_modifier: str = DEFAULT_HOTKEY_MODIFIER
    hotkey_key: str = DEFAULT_HOTKEY_KEY
    language: str = DEFAULT_LANGUAGE
    secondary_language: str = "en"
    model_repo: str = DEFAULT_MODEL
    launch_at_login: bool = False
    sound_effects: bool = True


def load_config() -> Config:
    """Load config from disk, returning defaults if missing or invalid."""
    if not os.path.exists(CONFIG_FILE):
        return Config()
    try:
        with open(CONFIG_FILE, "r") as f:
            data = json.load(f)
        return Config(**{k: v for k, v in data.items() if k in Config.__dataclass_fields__})
    except (json.JSONDecodeError, TypeError):
        return Config()


def save_config(config: Config) -> None:
    """Save config to disk, creating directory if needed."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(asdict(config), f, indent=2)
