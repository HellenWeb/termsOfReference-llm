from pathlib import Path
from tempfile import TemporaryDirectory
import logging
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from bot.states.dialogue import DialogueStates
from bot.services.documents_render import DocumentsRenderer, get_tz_generator


renderer = DocumentsRenderer()
router = Router(name=__name__)
logger = logging.getLogger(__name__)


@router.callback_query(F.data == "start_interview")
async def start_interview(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if callback.message is None:
        return

    try:
        await state.set_state(DialogueStates.interviewing)
        await state.update_data(history=[], answers={})

        generator = get_tz_generator()
        first_question = await generator.generate_next_message([
            {"role": "user", "content": "Начни интервью. Задай первый вопрос о проекте."}
        ])

        await state.update_data(history=[{"role": "assistant", "content": first_question}])
        await callback.message.answer(f"👋 Отлично, давайте вместе подготовим ТЗ!\n\n💬 {first_question}")
    except Exception:
        logger.exception("Ошибка при запуске интервью")
        await state.clear()
        await callback.message.answer(
            "😔 Не получилось начать интервью. Попробуйте ещё раз чуть позже."
        )


@router.message(StateFilter(DialogueStates.interviewing))
async def process_answer(message: Message, state: FSMContext):
    try:
        data = await state.get_data()
        history = data.get("history", [])
        answers = data.get("answers", {})

        answer = message.text or ""
        history.append({"role": "user", "content": answer})
        answers[f"answer_{len(answers)+1}"] = answer

        generator = get_tz_generator()
        next_response = await generator.generate_next_message(history)

        if next_response.strip().upper().startswith("DONE"):
            await state.set_state(DialogueStates.generating)
            await state.update_data(history=history, answers=answers)
            await message.answer("✅ Спасибо за ответы! Уже собираю ваше техническое задание 📄✨")

            tz_text = await generator.generate_tz(answers, history)
            with TemporaryDirectory(prefix="telegram-tz-") as temp_dir:
                docx_path, pdf_path = renderer.save_tz_files(tz_text, Path(temp_dir))
                await message.answer(
                    "🎉 Готово! Ваше техническое задание подготовлено.\n"
                    "📎 Прикрепила версии в DOCX и PDF — выберите удобную!"
                )
                await message.answer_document(
                    FSInputFile(docx_path), caption="📝 Техническое задание (DOCX)"
                )
                await message.answer_document(
                    FSInputFile(pdf_path), caption="📄 Техническое задание (PDF)"
                )
            await state.clear()
            return

        history.append({"role": "assistant", "content": next_response})
        await state.update_data(history=history, answers=answers)
        await message.answer(f"💬 {next_response}")
    except Exception:
        logger.exception("Ошибка при обработке ответа или подготовке/отправке ТЗ")
        await state.set_state(DialogueStates.interviewing)
        await message.answer(
            "😔 Не получилось обработать ответ или подготовить файлы. "
            "Ваши ответы сохранены — попробуйте ещё раз чуть позже. "
            "Если ошибка повторится, сообщите администратору бота."
        )
