"""Per-clip post text (title, description, hashtags)."""

from typing import Any

POST_LANGUAGES = ("auto", "id", "en")


def normalize_post_language(value: Any) -> str:
    """Return ``auto``, ``id`` or ``en``. Missing or blank means ``auto``."""
    if value is None:
        return "auto"
    if not isinstance(value, str):
        raise ValueError("post_language must be auto, id or en")
    cleaned = value.strip().lower()
    if not cleaned:
        return "auto"
    if cleaned not in POST_LANGUAGES:
        raise ValueError("post_language must be auto, id or en")
    return cleaned
