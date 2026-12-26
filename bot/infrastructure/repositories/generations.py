from datetime import UTC, datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from bot.domain.enums import GenerationStatus
from bot.domain.models import GenerationTaskData
from bot.infrastructure.db.models import GenerationTask


class SqlAlchemyGenerationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, user_id: int, payload: dict) -> GenerationTaskData:
        task = GenerationTask(user_id=user_id, input_payload=payload)
        self._session.add(task)
        await self._session.commit()
        await self._session.refresh(task)
        return GenerationTaskData(
            id=str(task.id),
            user_id=user_id,
            status=task.status,
            input_payload=task.input_payload,
            created_at=task.created_at,
        )

    async def get_by_id(self, task_id: str) -> GenerationTaskData | None:
        stmt = (
            select(GenerationTask)
            .options(selectinload(GenerationTask.user))
            .where(GenerationTask.id == task_id)
        )
        result = await self._session.execute(stmt)
        task = result.scalar_one_or_none()
        if task is None:
            return None
        return GenerationTaskData(
            id=str(task.id),
            user_id=task.user_id,
            status=task.status,
            input_payload=task.input_payload,
            telegram_id=task.user.telegram_id if task.user else None,
            error_message=task.error_message,
            result_url=task.result_url,
            created_at=task.created_at,
        )

    async def set_status(
        self,
        task_id: str,
        status: GenerationStatus,
        *,
        error_message: str | None = None,
        result_url: str | None = None,
    ) -> None:
        task = await self._session.get(GenerationTask, task_id)
        if task is None:
            raise LookupError(f"Generation task {task_id} not found")
        task.status = status
        task.error_message = error_message
        task.result_url = result_url
        now = datetime.now(UTC)
        if status == GenerationStatus.PROCESSING:
            task.started_at = now
        elif status in (GenerationStatus.COMPLETED, GenerationStatus.FAILED):
            task.finished_at = now
        await self._session.commit()
