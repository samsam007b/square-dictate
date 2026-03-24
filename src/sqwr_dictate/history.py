"""Dictation history — stores all transcriptions with metadata."""

import json
import os
import time
from dataclasses import dataclass, asdict
from typing import List

from .constants import CONFIG_DIR

_HISTORY_FILE = os.path.join(CONFIG_DIR, "history.json")
_MAX_ENTRIES = 500


@dataclass
class DictationEntry:
    text: str
    timestamp: float
    duration: float  # recording duration in seconds
    language: str = "fr"

    @property
    def time_str(self) -> str:
        return time.strftime("%H:%M", time.localtime(self.timestamp))

    @property
    def date_str(self) -> str:
        return time.strftime("%d/%m/%Y", time.localtime(self.timestamp))

    @property
    def day_key(self) -> str:
        """Return YYYY-MM-DD for grouping."""
        return time.strftime("%Y-%m-%d", time.localtime(self.timestamp))

    @property
    def day_label(self) -> str:
        """Human-friendly day label: Aujourd'hui / Hier / date."""
        today = time.strftime("%Y-%m-%d")
        yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        dk = self.day_key
        if dk == today:
            return "Aujourd'hui"
        elif dk == yesterday:
            return "Hier"
        else:
            return time.strftime("%A %d %B", time.localtime(self.timestamp)).capitalize()

    @property
    def duration_str(self) -> str:
        s = int(self.duration)
        if s < 60:
            return f"{s}s"
        return f"{s // 60}m{s % 60:02d}s"


class DictationHistory:
    """Persistent history of all dictations."""

    def __init__(self):
        self._entries: List[DictationEntry] = []
        self._load()

    def add(self, text: str, duration: float, language: str = "fr") -> DictationEntry:
        """Add a new dictation entry and save."""
        entry = DictationEntry(
            text=text,
            timestamp=time.time(),
            duration=duration,
            language=language,
        )
        self._entries.insert(0, entry)  # newest first
        if len(self._entries) > _MAX_ENTRIES:
            self._entries = self._entries[:_MAX_ENTRIES]
        self._save()
        return entry

    def delete(self, index: int) -> None:
        """Delete entry at given index."""
        if 0 <= index < len(self._entries):
            self._entries.pop(index)
            self._save()

    @property
    def entries(self) -> List[DictationEntry]:
        return self._entries

    @property
    def total_words(self) -> int:
        return sum(len(e.text.split()) for e in self._entries)

    def clear(self) -> None:
        self._entries.clear()
        self._save()

    def _load(self) -> None:
        if not os.path.exists(_HISTORY_FILE):
            return
        try:
            with open(_HISTORY_FILE, "r") as f:
                data = json.load(f)
            self._entries = [DictationEntry(**e) for e in data]
        except (json.JSONDecodeError, TypeError, KeyError):
            self._entries = []

    def _save(self) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(_HISTORY_FILE, "w") as f:
            json.dump([asdict(e) for e in self._entries], f, ensure_ascii=False, indent=2)
