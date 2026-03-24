"""Text formatter — adds paragraphs, lists, and structure to raw transcription."""

import re
from typing import List

from .transcriber import TranscriptionSegment

# Pause threshold (seconds) between segments to trigger a paragraph break
PARAGRAPH_PAUSE = 1.5

# Patterns that indicate a new numbered point
_LIST_PATTERNS = [
    # "point 1", "point 2", etc.
    r"(?i)\bpoint\s+(\d+)\b",
    # "premièrement", "deuxièmement", "troisièmement"
    r"(?i)\b(premi[eè]rement|deuxi[eè]mement|troisi[eè]mement|quatri[eè]mement|cinqui[eè]mement)\b",
    # "primo", "secundo", "tertio"
    r"(?i)\b(primo|secundo|tertio|quarto)\b",
    # "d'abord", "ensuite", "enfin", "puis", "finalement"
    r"(?i)\b(d'abord|ensuite|enfin|puis|finalement|pour commencer|pour finir)\b",
    # "numéro 1", "numéro 2"
    r"(?i)\bnum[eé]ro\s+(\d+)\b",
    # "1.", "2.", "3." spoken as words
    r"(?i)\b(un|deux|trois|quatre|cinq|six|sept|huit|neuf|dix)\s*[\.,]\s",
]

# Patterns that indicate the user wants a line break
_BREAK_PATTERNS = [
    r"(?i)\b(nouvelle ligne|retour [àa] la ligne|saut de ligne|[àa] la ligne)\b",
    r"(?i)\b(paragraphe suivant|nouveau paragraphe)\b",
]

# Ordinal to number mapping for list formatting
_ORDINALS = {
    "premièrement": "1", "premi\u00e8rement": "1", "premierement": "1",
    "deuxièmement": "2", "deuxi\u00e8mement": "2", "deuxiemement": "2",
    "troisièmement": "3", "troisi\u00e8mement": "3", "troisiemement": "3",
    "quatrièmement": "4", "quatri\u00e8mement": "4", "quatriemement": "4",
    "cinquièmement": "5", "cinqui\u00e8mement": "5", "cinquiemement": "5",
    "primo": "1", "secundo": "2", "tertio": "3", "quarto": "4",
}


def format_segments(segments: List[TranscriptionSegment]) -> str:
    """Format transcription segments into structured text with paragraphs."""
    if not segments:
        return ""

    parts = []
    for i, seg in enumerate(segments):
        text = seg.text.strip()
        if not text:
            continue

        # Detect pause-based paragraph breaks
        if i > 0 and parts:
            gap = seg.start - segments[i - 1].end
            if gap >= PARAGRAPH_PAUSE:
                parts.append("\n\n")

        parts.append(text)

    raw = " ".join(parts)
    # Clean up spaces around paragraph breaks
    raw = re.sub(r"\s*\n\n\s*", "\n\n", raw)

    # Apply formatting rules
    text = _apply_break_commands(raw)
    text = _apply_list_formatting(text)
    text = _clean_punctuation(text)

    return text.strip()


def format_plain(text: str) -> str:
    """Format plain text (no segments) — lighter formatting."""
    text = _apply_break_commands(text)
    text = _apply_list_formatting(text)
    text = _clean_punctuation(text)
    return text.strip()


def _apply_break_commands(text: str) -> str:
    """Replace spoken break commands with actual line breaks."""
    for pattern in _BREAK_PATTERNS:
        text = re.sub(pattern, "\n", text)
    return text


def _apply_list_formatting(text: str) -> str:
    """Convert spoken list markers to formatted numbered lists."""
    # "point 1" / "point 2" -> "\n1. "
    text = re.sub(
        r"(?i)\bpoint\s+(\d+)\s*[,:.]?\s*",
        lambda m: f"\n{m.group(1)}. ",
        text,
    )

    # "numéro 1" -> "\n1. "
    text = re.sub(
        r"(?i)\bnum[eé]ro\s+(\d+)\s*[,:.]?\s*",
        lambda m: f"\n{m.group(1)}. ",
        text,
    )

    # Ordinals -> "\n1. "
    for word, num in _ORDINALS.items():
        pattern = re.compile(re.escape(word) + r"\s*[,:.]?\s*", re.IGNORECASE)
        text = pattern.sub(f"\n{num}. ", text)

    # "d'abord" / "ensuite" / "enfin" -> paragraph break before
    for word in ["d'abord", "ensuite", "enfin", "puis", "finalement",
                 "pour commencer", "pour finir"]:
        pattern = re.compile(
            r"(?<=[.!?])\s*" + re.escape(word) + r"\s*[,:.]?\s*",
            re.IGNORECASE,
        )
        text = pattern.sub(f"\n\n{word.capitalize()}, ", text)

    # Clean leading newlines
    text = text.lstrip("\n")

    return text


def _clean_punctuation(text: str) -> str:
    """Fix common punctuation issues."""
    # Remove double spaces
    text = re.sub(r"  +", " ", text)
    # Fix space before punctuation (French style keeps space before : ; ! ?)
    text = re.sub(r"\s+([.,])", r"\1", text)
    # Ensure space after punctuation
    text = re.sub(r"([.!?,;:])([A-Za-zÀ-ÿ])", r"\1 \2", text)
    # Clean multiple newlines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text
