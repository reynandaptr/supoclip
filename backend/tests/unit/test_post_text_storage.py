from datetime import datetime, timezone

from src.webhooks import payload as payload_mod


def _payload(clip):
    return payload_mod.build_task_completed_payload(
        delivery_id="D",
        created_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
        task={"id": "T", "status": "completed"},
        clips=[clip],
        public_api_url="https://api.x",
        app_base_url="https://app.x",
    )


def test_payload_includes_post_text():
    clip = {
        "id": "C1", "clip_order": 1,
        "post_title": "A title", "post_description": "A description", "post_hashtags": "#a #b",
    }
    c = _payload(clip)["clips"][0]
    assert c["post_title"] == "A title"
    assert c["post_description"] == "A description"
    assert c["post_hashtags"] == "#a #b"


def test_payload_post_text_defaults_to_none():
    c = _payload({"id": "C1", "clip_order": 1})["clips"][0]
    for key in ("post_title", "post_description", "post_hashtags"):
        assert key in c and c[key] is None
