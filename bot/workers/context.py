from dataclasses import dataclass
from typing import Any
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from bot.config import Settings, get_settings
from bot.infrastructure.db.session import create_engine, create_session_factory
from bot.infrastructure.storage import ObjectStorage, create_storage
from bot.services.documents_render import DocumentsRenderer
from bot.services.llm import OpenAICompatibleLLMService
from bot.services.tz_generator import TZGenerator
from bot.utils.logging import configure_logging


@dataclass(slots=True)
class WorkerContext:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    tz_generator: TZGenerator
    renderer: DocumentsRenderer
    storage: ObjectStorage
    bot: Bot


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    session_factory = create_session_factory(settings, engine=engine)
    llm = OpenAICompatibleLLMService(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        model=settings.llm_model,
    )
    ctx["dependencies"] = WorkerContext(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        tz_generator=TZGenerator(llm),
        renderer=DocumentsRenderer(),
        storage=create_storage(settings),
        bot=Bot(token=settings.bot_token.get_secret_value()),
    )


async def shutdown(ctx: dict[str, Any]) -> None:
    """Корректно закрывает соединения при остановке воркера."""
    deps: WorkerContext | None = ctx.pop("dependencies", None)
    if deps is None:
        return
    await deps.bot.session.close()
    await deps.engine.dispose()
