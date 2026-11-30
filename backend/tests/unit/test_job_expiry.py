"""JOB_EXPIRES_SECONDS keeps queued jobs alive while the only video worker is offline."""

from types import SimpleNamespace

import pytest

from src.config import Config
from src.workers import job_queue
from src.workers.job_queue import JobQueue


class FakePool:
    def __init__(self):
        self.calls = []

    async def enqueue_job(self, function_name, *args, **kwargs):
        self.calls.append((function_name, args, kwargs))
        return SimpleNamespace(job_id="job-1")


@pytest.fixture
def pool(monkeypatch):
    fake = FakePool()

    async def get_pool():
        return fake

    monkeypatch.setattr(JobQueue, "get_pool", get_pool)
    return fake


def _config(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("JOB_EXPIRES_SECONDS", raising=False)
    else:
        monkeypatch.setenv("JOB_EXPIRES_SECONDS", value)
    monkeypatch.setattr(job_queue, "get_config", lambda: Config())


def test_config_defaults_to_arq_expiry(monkeypatch):
    monkeypatch.delenv("JOB_EXPIRES_SECONDS", raising=False)
    assert Config().job_expires_seconds == 0
    monkeypatch.setenv("JOB_EXPIRES_SECONDS", "604800")
    assert Config().job_expires_seconds == 604800


async def test_enqueue_passes_configured_expiry(monkeypatch, pool):
    _config(monkeypatch, "604800")
    await JobQueue.enqueue_job("process_video_task", "task-1")
    _, args, kwargs = pool.calls[0]
    assert args == ("task-1",)
    assert kwargs["_expires"] == 604800


async def test_enqueue_without_setting_keeps_arq_default(monkeypatch, pool):
    _config(monkeypatch, None)
    await JobQueue.enqueue_job("process_video_task", "task-1")
    assert "_expires" not in pool.calls[0][2]


async def test_explicit_expiry_wins(monkeypatch, pool):
    _config(monkeypatch, "604800")
    await JobQueue.enqueue_job("process_video_task", "task-1", _expires=60)
    assert pool.calls[0][2]["_expires"] == 60
