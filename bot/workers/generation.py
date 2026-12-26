import asyncio
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from aiogram import Bot
from aiogram.types import FSInputFile
from bot.domain.enums import GenerationStatus
from bot.infrastructure.repositories.generations import SqlAlchemyGenerationRepository
from bot.workers.context import WorkerContext

logger = logging.getLogger(__name__)

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_PDF_MIME = "application/pdf"
_MAX_ERROR_LEN = 1000


async def _send_result_to_user(
    bot: Bot,
    telegram_id: int,
    docx_path: Path,
    pdf_path: Path,
) -> None:
    try:
        await bot.send_message(
            telegram_id,
            "🎉 Готово! Ваше техническое задание подготовлено.\n"
            "📎 Прикрепил версии в DOCX и PDF — выберите удобную!",
        )
        await bot.send_document(
            telegram_id,
            FSInputFile(docx_path),
            caption="📝 Техническое задание (DOCX)",
        )
        await bot.send_document(
            telegram_id,
            FSInputFile(pdf_path),
            caption="📄 Техническое задание (PDF)",
        )
    except Exception:
        # Ошибка доставки в Telegram (например, бот заблокирован) не должна откатывать готовое ТЗ
        logger.exception("Не удалось отправить готовое ТЗ пользователю %s", telegram_id)


async def _send_error_to_user(bot: Bot, telegram_id: int) -> None:
    try:
        await bot.send_message(
            telegram_id,
            "😔 Не получилось подготовить техническое задание. "
            "Попробуйте ещё раз чуть позже или обратитесь к администратору.",
        )
    except Exception:
        logger.exception("Не удалось отправить уведомление об ошибке пользователю %s", telegram_id)


async def generate_tz_task(ctx: dict[str, Any], task_id: str) -> None:
    """Фоновая задача arq: генерирует ТЗ, собирает DOCX/PDF, загружает в хранилище и уведомляет пользователя."""
    deps: WorkerContext = ctx["dependencies"]

    # Короткая сессия: читаем задачу и помечаем PROCESSING, чтобы не держать БД открытой во время LLM-запроса
    async with deps.session_factory() as session:
        repo = SqlAlchemyGenerationRepository(session)
        task = await repo.get_by_id(task_id)
        if task is None:
            logger.warning("Задача генерации не найдена: %s", task_id)
            return
        if task.status == GenerationStatus.COMPLETED:
            logger.info("Задача генерации %s уже выполнена, пропускаем", task_id)
            return
        await repo.set_status(task_id, GenerationStatus.PROCESSING)

    try:
        payload = task.input_payload or {}
        answers = payload.get("answers", {})
        history = payload.get("history", [])
        if not isinstance(answers, dict) or not isinstance(history, list):
            raise ValueError("Некорректный формат входных данных задачи")

        tz_text = await deps.tz_generator.generate_tz(answers, history)

        with TemporaryDirectory(prefix="telegram-tz-") as tmp_dir:
            docx_path, pdf_path = await asyncio.to_thread(
                deps.renderer.save_tz_files,
                tz_text,
                Path(tmp_dir),
            )

            docx_url = await deps.storage.upload_file(
                docx_path,
                f"generations/{task_id}/technical_specification.docx",
                content_type=_DOCX_MIME,
            )
            pdf_url = await deps.storage.upload_file(
                pdf_path,
                f"generations/{task_id}/technical_specification.pdf",
                content_type=_PDF_MIME,
            )

            result_url = json.dumps({"docx": docx_url, "pdf": pdf_url}, ensure_ascii=False)
            async with deps.session_factory() as session:
                repo = SqlAlchemyGenerationRepository(session)
                await repo.set_status(
                    task_id,
                    GenerationStatus.COMPLETED,
                    result_url=result_url,
                )

            if task.telegram_id is not None:
                await _send_result_to_user(deps.bot, task.telegram_id, docx_path, pdf_path)

        logger.info("Задача генерации %s успешно завершена", task_id)
    except Exception as exc:
        logger.exception("Ошибка при выполнении задачи генерации %s", task_id)
        async with deps.session_factory() as session:
            repo = SqlAlchemyGenerationRepository(session)
            await repo.set_status(
                task_id,
                GenerationStatus.FAILED,
                error_message=str(exc)[:_MAX_ERROR_LEN],
            )
        if task.telegram_id is not None:
            await _send_error_to_user(deps.bot, task.telegram_id)
