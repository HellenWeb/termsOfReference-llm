"""arq job functions; orchestration is intentionally a skeleton."""

from typing import Any


async def generate_tz_task(ctx: dict[str, Any], task_id: str) -> None:
    pass


class WorkerSettings:
    """arq WorkerSettings configuration entry point."""

    functions = [generate_tz_task]
    on_startup = None
    on_shutdown = None
    redis_settings = None
    max_jobs = None
    job_timeout = None
    keep_result = None
