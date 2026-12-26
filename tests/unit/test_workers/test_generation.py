import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from bot.domain.enums import GenerationStatus
from bot.infrastructure.db.base import Base
from bot.infrastructure.db.models import GenerationTask, User
from bot.infrastructure.storage import LocalObjectStorage
from bot.workers.generation import generate_tz_task


@pytest.fixture
async def session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    await engine.dispose()


def _make_fake_renderer():
    class FakeRenderer:
        def save_tz_files(self, tz_text: str, output_dir: Path) -> tuple[Path, Path]:
            docx_path = output_dir / "technical_specification.docx"
            pdf_path = output_dir / "technical_specification.pdf"
            docx_path.write_bytes(b"docx-content")
            pdf_path.write_bytes(b"pdf-content")
            return docx_path, pdf_path

    return FakeRenderer()


async def test_generate_tz_task_success(session_factory, tmp_path: Path):
    async with session_factory() as session:
        user = User(telegram_id=123456, username="tester")
        session.add(user)
        await session.flush()
        task = GenerationTask(
            user_id=user.id,
            input_payload={"answers": {"q1": "CRM для кофейни"}, "history": []},
        )
        session.add(task)
        await session.commit()
        task_id = task.id

    tz_generator = SimpleNamespace(generate_tz=AsyncMock(return_value="# ТЗ\nГотово"))
    bot = SimpleNamespace(send_message=AsyncMock(), send_document=AsyncMock())
    deps = SimpleNamespace(
        session_factory=session_factory,
        tz_generator=tz_generator,
        renderer=_make_fake_renderer(),
        storage=LocalObjectStorage(tmp_path / "artifacts"),
        bot=bot,
    )

    await generate_tz_task({"dependencies": deps}, task_id)

    async with session_factory() as session:
        updated = await session.get(GenerationTask, task_id)
        assert updated is not None
        assert updated.status == GenerationStatus.COMPLETED
        assert updated.started_at is not None
        assert updated.finished_at is not None
        assert updated.error_message is None
        urls = json.loads(updated.result_url or "{}")
        assert Path(urls["docx"]).exists()
        assert Path(urls["pdf"]).exists()

    tz_generator.generate_tz.assert_awaited_once_with({"q1": "CRM для кофейни"}, [])
    bot.send_message.assert_awaited_once()
    assert bot.send_document.await_count == 2


async def test_generate_tz_task_marks_failed_on_error(session_factory, tmp_path: Path):
    async with session_factory() as session:
        user = User(telegram_id=654321, username="tester")
        session.add(user)
        await session.flush()
        task = GenerationTask(user_id=user.id, input_payload={"answers": {"q1": "Бот"}})
        session.add(task)
        await session.commit()
        task_id = task.id

    tz_generator = SimpleNamespace(generate_tz=AsyncMock(side_effect=RuntimeError("LLM timeout")))
    bot = SimpleNamespace(send_message=AsyncMock(), send_document=AsyncMock())
    deps = SimpleNamespace(
        session_factory=session_factory,
        tz_generator=tz_generator,
        renderer=_make_fake_renderer(),
        storage=LocalObjectStorage(tmp_path / "artifacts"),
        bot=bot,
    )

    await generate_tz_task({"dependencies": deps}, task_id)

    async with session_factory() as session:
        updated = await session.get(GenerationTask, task_id)
        assert updated is not None
        assert updated.status == GenerationStatus.FAILED
        assert updated.error_message == "LLM timeout"
        assert updated.finished_at is not None

    bot.send_message.assert_awaited_once()
    bot.send_document.assert_not_awaited()


async def test_generate_tz_task_missing_id_does_nothing(session_factory, tmp_path: Path):
    tz_generator = SimpleNamespace(generate_tz=AsyncMock())
    bot = SimpleNamespace(send_message=AsyncMock(), send_document=AsyncMock())
    deps = SimpleNamespace(
        session_factory=session_factory,
        tz_generator=tz_generator,
        renderer=_make_fake_renderer(),
        storage=LocalObjectStorage(tmp_path / "artifacts"),
        bot=bot,
    )

    await generate_tz_task({"dependencies": deps}, "non-existent-id")

    tz_generator.generate_tz.assert_not_awaited()
    bot.send_message.assert_not_awaited()
