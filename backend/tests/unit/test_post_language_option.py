from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from src.api.routes import tasks
from src.post_text import normalize_post_language
from src.services.video_service import VideoService


def test_normalize_post_language():
    assert normalize_post_language(None) == "auto"
    assert normalize_post_language("") == "auto"
    assert normalize_post_language("  ") == "auto"
    assert normalize_post_language("ID") == "id"
    assert normalize_post_language(" en ") == "en"
    assert normalize_post_language("auto") == "auto"
    for bad in ("fr", 5, ["id"]):
        with pytest.raises(ValueError):
            normalize_post_language(bad)


@pytest.fixture
def creation(monkeypatch):
    billing = {"max_youtube_duration_seconds": 5400, "max_upload_duration_seconds": 5400}
    assert_can_create = AsyncMock(return_value=billing)
    monkeypatch.setattr(tasks.BillingService, "assert_can_create_task", assert_can_create)
    monkeypatch.setattr(tasks, "_get_user_id_from_headers", AsyncMock(return_value="user-1"))
    monkeypatch.setattr(tasks, "_save_task_source_metadata", AsyncMock())
    monkeypatch.setattr(
        tasks, "async_get_youtube_video_info", AsyncMock(return_value={"duration": 600, "title": "T"})
    )
    service = SimpleNamespace(
        video_service=VideoService(),
        create_task_with_source=AsyncMock(return_value="task-1"),
    )
    monkeypatch.setattr(tasks, "TaskService", lambda _db: service)
    queue = SimpleNamespace(enqueue_processing_job=AsyncMock(return_value="job-1"))

    def make_request(**extra):
        body = {"source": {"url": "https://youtu.be/abcdefghijk"}, **extra}
        return SimpleNamespace(
            json=AsyncMock(return_value=body),
            app=SimpleNamespace(state=SimpleNamespace(queue_adapter=queue)),
        )

    return make_request, service, queue, assert_can_create


@pytest.mark.asyncio
async def test_create_task_rejects_bad_post_language(creation):
    make_request, service, queue, assert_can_create = creation
    with pytest.raises(HTTPException) as error:
        await tasks.create_task(make_request(post_language="fr"), db=None)
    assert error.value.status_code == 422
    assert error.value.detail == "post_language must be auto, id or en"
    assert_can_create.assert_not_awaited()
    service.create_task_with_source.assert_not_awaited()
    queue.enqueue_processing_job.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_task_passes_post_language(creation):
    make_request, service, _queue, _ = creation
    await tasks.create_task(make_request(post_language="ID"), db=None)
    assert service.create_task_with_source.await_args.kwargs["post_language"] == "id"


@pytest.mark.asyncio
async def test_create_task_defaults_post_language_to_auto(creation):
    make_request, service, _queue, _ = creation
    await tasks.create_task(make_request(), db=None)
    assert service.create_task_with_source.await_args.kwargs["post_language"] == "auto"
