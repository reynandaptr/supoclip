"""Per-clip post text (title, description, hashtags)."""

import asyncio
import re
from typing import Any

from pydantic import BaseModel, Field
from pydantic_ai import Agent, NativeOutput

from . import ai
from .config import get_config
from .runtime_settings import apply_settings_to_process_env

POST_TEXT_TIMEOUT_SECONDS = 60
MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 600
MAX_HASHTAGS = 8
MAX_HASHTAG_CHARS = 50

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


class ClipPostText(BaseModel):
    """Generated post text for one clip."""

    clip_id: str = Field(description="The id of the clip this text is for, copied exactly")
    title: str = Field(description="Post title, at most 100 characters, no hashtags")
    description: str = Field(description="Post description, at most 600 characters, no hashtags")
    hashtags: list[str] = Field(description="3 to 8 hashtags relevant to the clip")


class PostTextBatch(BaseModel):
    items: list[ClipPostText] = Field(description="One entry per clip")


def normalize_hashtags(tags: list[str]) -> str:
    """Clean tags to ``#word`` tokens, dedupe case-insensitively, keep at most 8."""
    seen: set[str] = set()
    out: list[str] = []
    for tag in tags:
        word = "".join(ch for ch in str(tag) if ch.isalnum() or ch == "_")
        word = word[:MAX_HASHTAG_CHARS]
        if not word or word.lower() in seen:
            continue
        seen.add(word.lower())
        out.append(f"#{word}")
        if len(out) == MAX_HASHTAGS:
            break
    return " ".join(out)


def sanitize_post_text(item: ClipPostText) -> tuple[str, str, str] | None:
    """Return (title, description, hashtags), or None when the title is empty."""
    title = " ".join(item.title.replace("#", "").split())[:MAX_TITLE_CHARS].strip()
    if not title:
        return None
    description = re.sub(r"#\w+", "", item.description)
    description = " ".join(description.split())[:MAX_DESCRIPTION_CHARS].strip()
    return title, description, normalize_hashtags(item.hashtags)


_LANGUAGE_RULES = {
    "id": "Bahasa Indonesia",
    "en": "English",
    "auto": "the language the task instructions ask for, otherwise the transcript's language",
}


def build_post_text_prompt(
    clips: list[dict],
    *,
    language: str,
    instructions: str | None,
    source_title: str | None,
) -> str:
    lines = [
        "Write social media post text (TikTok / YouTube Shorts) for each clip below.",
        f"Write everything in {_LANGUAGE_RULES.get(language, _LANGUAGE_RULES['auto'])}.",
        "For each clip return: clip_id (copied exactly), title (max 100 characters, no # sign), "
        "description (max 600 characters, no hashtags), hashtags (3 to 8, each a single word "
        "with letters, digits or underscore only).",
        "Don't put the part number (e.g. \"Part 2\", \"Bagian 2\") in the title; it is added automatically.",
        "Return exactly one entry per clip.",
    ]
    if source_title:
        lines.append(f"Source video title: {source_title}")
    if instructions and instructions.strip():
        lines.append(f"Task instructions from the user: {instructions.strip()}")
    lines.append("Clips:")
    for clip in clips:
        part = clip.get("part_number")
        part_segment = f"part {part} | " if part is not None else ""
        lines.append(
            f"- clip_id: {clip['id']} | {part_segment}"
            f"{clip.get('duration')}s | hook: {clip.get('hook_title')}\n"
            f"  transcript: {clip.get('text')}"
        )
    if language in ("id", "en"):
        lines.append(
            f"Language rule: write every title, description and hashtag in "
            f"{_LANGUAGE_RULES[language]} even if the instructions above ask for another "
            "language; the instructions only steer content and tone."
        )
    return "\n".join(lines)


def _post_text_agent() -> Agent[None, PostTextBatch]:
    runtime_config = get_config()
    apply_settings_to_process_env(runtime_config.as_runtime_settings())
    config_error = ai._get_missing_llm_key_error(runtime_config.llm, runtime_config)
    if config_error:
        raise RuntimeError(config_error)
    return Agent[None, PostTextBatch](
        model=ai._build_transcript_model(runtime_config),
        output_type=NativeOutput(PostTextBatch, strict=True)
        if ai._uses_native_output(runtime_config.llm)
        else PostTextBatch,
        system_prompt="You write concise, engaging social media post text for short video clips.",
        output_retries=2,
    )


async def generate_post_text(
    clips: list[dict],
    *,
    language: str,
    instructions: str | None,
    source_title: str | None,
) -> dict[str, tuple[str, str, str]]:
    """Generate (title, description, hashtags) per clip id. May raise."""
    prompt = build_post_text_prompt(
        clips, language=language, instructions=instructions, source_title=source_title
    )
    agent = _post_text_agent()
    result = await asyncio.wait_for(agent.run(prompt), POST_TEXT_TIMEOUT_SECONDS)
    known = {clip["id"] for clip in clips}
    out: dict[str, tuple[str, str, str]] = {}
    seen: set[str] = set()
    for item in result.output.items:
        if item.clip_id not in known or item.clip_id in seen:
            continue
        seen.add(item.clip_id)
        cleaned = sanitize_post_text(item)
        if cleaned:
            out[item.clip_id] = cleaned
    return out
