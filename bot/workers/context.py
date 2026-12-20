from dataclasses import dataclass
from arq.connections import RedisSettings
from bot.config import Settings
from functools import lru_cache
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

@dataclass(slots=True)
class WorkerContext:
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    SQLAlcheySession: Any
    ObjectStorageClient: Any


async def startup(ctx: dict) -> None:
    settings = Settings()
    ctx["dependencies"] = WorkerContext(settings=settings)


async def shutdown(ctx: dict) -> None:
    ctx.pop("dependencies", None)

@lru_cache(maxsize=1)
async def get_settings(ctx: dict) -> Settings:
    return ctx["dependencies"].settings
