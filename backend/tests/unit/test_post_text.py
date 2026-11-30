import asyncio
from types import SimpleNamespace

import pytest

from src import post_text
from src.post_text import (
    ClipPostText,
    PostTextBatch,
    build_post_text_prompt,
    generate_post_text,
    normalize_hashtags,
    sanitize_post_text,
)


def test_normalize_hashtags_cleans_tokens():
    tags = ["tips hidup", "#Tips!!", "#tips", "horor", "#a", "#b", "#c", "#d", "#e", "#f"]
    assert normalize_hashtags(tags) == "#tipshidup #Tips #horor #a #b #c #d #e"


def test_sanitize_clamps_lengths():
    item = ClipPostText(clip_id="c1", title="x" * 150, description="d", hashtags=[])
    assert len(sanitize_post_text(item)[0]) == 100
    item = ClipPostText(clip_id="c1", title="#x Title", description="d", hashtags=[])
    assert sanitize_post_text(item)[0] == "x Title"
    item = ClipPostText(clip_id="c1", title="t", description="y" * 800, hashtags=[])
    assert len(sanitize_post_text(item)[1]) == 600


def test_sanitize_strips_description_hashtags_and_empty_title():
    item = ClipPostText(clip_id="c1", title="T", description="nice #clip here #fyp", hashtags=["a"])
    assert sanitize_post_text(item) == ("T", "nice here", "#a")
    assert sanitize_post_text(ClipPostText(clip_id="c1", title=" # ", description="d", hashtags=[])) is None


def test_prompt_mentions_language_and_clips():
    clips = [
        {"id": "c1", "hook_title": "H1", "text": "halo", "duration": 30, "part_number": 1},
        {"id": "c2", "hook_title": "H2", "text": "dunia", "duration": 40, "part_number": 2},
    ]
    prompt = build_post_text_prompt(clips, language="id", instructions=None, source_title="Vid")
    assert "Bahasa Indonesia" in prompt
    assert "c1" in prompt and "c2" in prompt
    auto = build_post_text_prompt(clips, language="auto", instructions="make it English", source_title=None)
    assert "the language the task instructions ask for, otherwise the transcript's language" in auto


class _FakeAgent:
    def __init__(self, items=None, delay=0):
        self.items, self.delay = items or [], delay

    async def run(self, prompt):
        await asyncio.sleep(self.delay)
        return SimpleNamespace(output=PostTextBatch(items=self.items))


CLIPS = [{"id": "c1", "hook_title": "H", "text": "t", "duration": 30, "part_number": 1}]


async def test_generate_ignores_unknown_and_missing_clips(monkeypatch):
    items = [
        ClipPostText(clip_id="c1", title="First", description="d1", hashtags=["a"]),
        ClipPostText(clip_id="c1", title="Second", description="d2", hashtags=["b"]),
        ClipPostText(clip_id="zz", title="Other", description="d", hashtags=["c"]),
    ]
    monkeypatch.setattr(post_text, "_post_text_agent", lambda: _FakeAgent(items))
    result = await generate_post_text(CLIPS, language="en", instructions=None, source_title=None)
    assert set(result) == {"c1"}
    assert result["c1"][0] == "First"


async def test_generate_times_out(monkeypatch):
    monkeypatch.setattr(post_text, "_post_text_agent", lambda: _FakeAgent(delay=1))
    monkeypatch.setattr(post_text, "POST_TEXT_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(TimeoutError):
        await generate_post_text(CLIPS, language="en", instructions=None, source_title=None)
