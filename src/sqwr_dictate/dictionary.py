"""Dictionary — custom word replacements applied after transcription."""

import json
import os
import re
from typing import Dict

from .constants import CONFIG_DIR

_DICT_FILE = os.path.join(CONFIG_DIR, "dictionary.json")


class Dictionary:
    """Stores word/phrase replacement pairs and applies them to text."""

    def __init__(self):
        self._replacements: Dict[str, str] = {}
        self._load()

    @property
    def replacements(self) -> Dict[str, str]:
        return dict(self._replacements)

    def add(self, trigger: str, replacement: str) -> None:
        self._replacements[trigger.lower()] = replacement
        self._save()

    def remove(self, trigger: str) -> None:
        self._replacements.pop(trigger.lower(), None)
        self._save()

    def apply(self, text: str) -> str:
        """Apply all replacements to transcribed text (case-insensitive match)."""
        if not self._replacements:
            return text
        for trigger, replacement in self._replacements.items():
            pattern = re.compile(re.escape(trigger), re.IGNORECASE)
            text = pattern.sub(replacement, text)
        return text

    def _load(self) -> None:
        if not os.path.exists(_DICT_FILE):
            return
        try:
            with open(_DICT_FILE, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._replacements = {k.lower(): v for k, v in data.items()}
        except (json.JSONDecodeError, TypeError):
            self._replacements = {}

    def _save(self) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(_DICT_FILE, "w") as f:
            json.dump(self._replacements, f, ensure_ascii=False, indent=2)
