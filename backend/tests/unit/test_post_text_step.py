from unittest.mock import AsyncMock

import pytest

from src.services import task_service as ts
from src.services.task_service import TaskService

TASK = {
    "id": "T1",
    "post_language": "id",
    "source_title": "Src",
    "workflow_options": {"instructions": "  be punchy "},
}


def _clip(i):
    return {"id": i, "hook_title": f"h{i}", "text": "t", "duration": 10, "part_number": None}


def _service(monkeypatch, gen):
    service = TaskService(db=AsyncMock())
    service.clip_repo.get_clips_by_task = AsyncMock(return_value=[_clip("a"), _clip("b"), _clip("zz")])
    service.clip_repo.update_clip_post_text = AsyncMock()
    monkeypatch.setattr(ts, "generate_post_text", gen)
    return service


@pytest.mark.asyncio
async def test_write_post_text_stores_results(monkeypatch):
    gen = AsyncMock(return_value={"a": ("T-a", "D-a", "#a"), "b": ("T-b", "D-b", "#b")})
    service = _service(monkeypatch, gen)
    await service._write_post_text(TASK, ["a", "b"])
    calls = [c.args for c in service.clip_repo.update_clip_post_text.await_args_list]
    assert calls == [
        (service.db, "a", "T-a", "D-a", "#a"),
        (service.db, "b", "T-b", "D-b", "#b"),
    ]
    sent = gen.await_args
    assert [c["id"] for c in sent.args[0]] == ["a", "b"]
    assert sent.kwargs == {"language": "id", "instructions": "be punchy", "source_title": "Src"}


@pytest.mark.asyncio
async def test_write_post_text_swallows_errors(monkeypatch):
    service = _service(monkeypatch, AsyncMock(side_effect=TimeoutError()))
    await service._write_post_text(TASK, ["a", "b"])
    service.clip_repo.update_clip_post_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_write_post_text_rolls_back_when_storing_fails(monkeypatch):
    gen = AsyncMock(return_value={"a": ("T", "D", "#")})
    service = _service(monkeypatch, gen)
    service.clip_repo.update_clip_post_text.side_effect = RuntimeError("db")
    await service._write_post_text({"id": "T1"}, ["a"])
    service.db.rollback.assert_awaited()
    assert gen.await_args.kwargs["language"] == "auto"
    assert gen.await_args.kwargs["instructions"] is None


@pytest.mark.asyncio
async def test_write_post_text_reports_progress(monkeypatch):
    service = _service(monkeypatch, AsyncMock(return_value={}))
    cb = AsyncMock()
    await service._write_post_text(TASK, ["a"], progress_callback=cb)
    cb.assert_awaited_once_with(99, "Writing post text…", "processing")
