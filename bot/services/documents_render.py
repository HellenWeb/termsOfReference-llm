import re
from pathlib import Path
from docx import Document
from fpdf import FPDF

from bot.config import get_settings
from bot.services.llm import OpenAICompatibleLLMService
from bot.services.tz_generator import TZGenerator

_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
_INLINE_PATTERN = re.compile(
    r"\*\*(.+?)\*\*|__(.+?)__|\*(.+?)\*|_(.+?)_"
)


class DocumentsRenderer:
    """Рендерит текст технического задания в DOCX и PDF."""

    @staticmethod
    def _parse_inline_markdown(text: str) -> list[tuple[str, bool, bool]]:
        runs: list[tuple[str, bool, bool]] = []
        pos = 0
        for match in _INLINE_PATTERN.finditer(text):
            if match.start() > pos:
                runs.append((text[pos:match.start()], False, False))
            bold_double, bold_underscore, italic_star, italic_underscore = match.groups()
            if bold_double is not None:
                runs.append((bold_double, True, False))
            elif bold_underscore is not None:
                runs.append((bold_underscore, True, False))
            elif italic_star is not None:
                runs.append((italic_star, False, True))
            else:
                runs.append((italic_underscore, False, True))
            pos = match.end()
        if pos < len(text):
            runs.append((text[pos:], False, False))
        return runs

    @staticmethod
    def _strip_list_prefix(line: str) -> tuple[str, bool]:
        """Убирает маркер списка ('- '/'* ') и сообщает, был ли он найден."""
        if line.startswith("- ") or line.startswith("* "):
            return line[2:], True
        return line, False

    @classmethod
    def _render_docx_line(cls, doc: Document, line: str) -> None:
        text, is_list_item = cls._strip_list_prefix(line)
        paragraph = doc.add_paragraph(style="List Bullet" if is_list_item else None)
        for run_text, bold, italic in cls._parse_inline_markdown(text):
            run = paragraph.add_run(run_text)
            run.bold = bold
            run.italic = italic

    @classmethod
    def _save_as_docx(cls, tz_text: str, docx_path: Path) -> None:
        doc = Document()
        doc.add_heading("Техническое задание", level=0)
        for line in tz_text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("### "):
                doc.add_heading(line[4:], level=3)
            elif line.startswith("## "):
                doc.add_heading(line[3:], level=2)
            elif line.startswith("# "):
                doc.add_heading(line[2:], level=1)
            else:
                cls._render_docx_line(doc, line)
        doc.save(str(docx_path))

    @staticmethod
    def _register_pdf_fonts(pdf: FPDF) -> None:
        pdf.add_font("Unicode", "", str(_FONTS_DIR / "DejaVuSans.ttf"))
        pdf.add_font("Unicode", "B", str(_FONTS_DIR / "DejaVuSans-Bold.ttf"))
        pdf.add_font("Unicode", "I", str(_FONTS_DIR / "DejaVuSans-Oblique.ttf"))
        pdf.add_font("Unicode", "BI", str(_FONTS_DIR / "DejaVuSans-BoldOblique.ttf"))

    @classmethod
    def _render_pdf_line(cls, pdf: FPDF, line: str, *, h: float) -> None:
        text, is_list_item = cls._strip_list_prefix(line)
        if is_list_item:
            text = f"• {text}"
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(w=pdf.epw, h=h, text=text, markdown=True)

    @classmethod
    def _save_as_pdf(cls, tz_text: str, pdf_path: Path) -> None:
        pdf = FPDF(format="A4")
        pdf.set_margins(15, 15, 15)
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        cls._register_pdf_fonts(pdf)
        pdf.set_font("Unicode", size=11)

        pdf.set_font("Unicode", style="B", size=16)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(w=pdf.epw, h=10, text="Техническое задание")
        pdf.ln(3)
        pdf.set_font("Unicode", size=11)

        for line in tz_text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("### "):
                pdf.set_font("Unicode", style="B", size=12)
                cls._render_pdf_line(pdf, line[4:], h=8)
                pdf.set_font("Unicode", size=11)
            elif line.startswith("## "):
                pdf.set_font("Unicode", style="B", size=13)
                cls._render_pdf_line(pdf, line[3:], h=8)
                pdf.set_font("Unicode", size=11)
            elif line.startswith("# "):
                pdf.set_font("Unicode", style="B", size=15)
                cls._render_pdf_line(pdf, line[2:], h=9)
                pdf.set_font("Unicode", size=11)
            else:
                cls._render_pdf_line(pdf, line, h=7)
        pdf.output(str(pdf_path))

    def save_tz_files(self, tz_text: str, output_dir: Path) -> tuple[Path, Path]:
        """Сохраняет ТЗ в DOCX и PDF и возвращает пути к обоим файлам."""
        docx_path = output_dir / "technical_specification.docx"
        pdf_path = output_dir / "technical_specification.pdf"
        self._save_as_docx(tz_text, docx_path)
        self._save_as_pdf(tz_text, pdf_path)
        return docx_path, pdf_path


def get_tz_generator() -> TZGenerator:
    """Создаёт экземпляр TZGenerator из текущих настроек."""
    settings = get_settings()
    llm = OpenAICompatibleLLMService(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        model=settings.llm_model,
    )
    return TZGenerator(llm)