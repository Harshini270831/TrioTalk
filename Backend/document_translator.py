import html
import os
import re
import shutil
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import fitz
from docx import Document

from translator import DOCUMENT_BATCH_SIZE, translate_texts


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx"}
OCR_LANGUAGE_CODES = {
    "English": "eng",
    "Tamil": "tam",
    "Hindi": "hin",
    "Telugu": "tel",
    "Malayalam": "mal",
    "Kannada": "kan",
    "Bengali": "ben",
    "Urdu": "urd",
    "Gujarati": "guj",
    "Punjabi": "pan",
    "Marathi": "mar",
    "Spanish": "spa",
    "French": "fra",
    "German": "deu",
    "Italian": "ita",
    "Portuguese": "por",
    "Japanese": "jpn",
    "Korean": "kor",
    "Chinese": "chi_sim",
    "Arabic": "ara",
    "Russian": "rus",
    "Thai": "tha",
    "Vietnamese": "vie",
}
RTL_LANGUAGES = {"Arabic", "Urdu"}
WINDOWS_FONTS_PATH = Path(
    os.environ.get("WINDIR", "C:\\Windows")
) / "Fonts"
FONT_FILES_BY_LANGUAGE = {
    "Arabic": ("tahoma.ttf", "arial.ttf"),
    "Urdu": ("tahoma.ttf", "Nirmala.ttc"),
    "Chinese": ("simsun.ttc", "arial.ttf"),
    "Japanese": ("YuGothR.ttc", "arial.ttf"),
    "Korean": ("malgun.ttf", "arial.ttf"),
    "Thai": ("LeelawUI.ttf", "arial.ttf"),
    "Tamil": ("Nirmala.ttc", "arial.ttf"),
    "Hindi": ("Nirmala.ttc", "arial.ttf"),
    "Telugu": ("Nirmala.ttc", "arial.ttf"),
    "Malayalam": ("Nirmala.ttc", "arial.ttf"),
    "Kannada": ("Nirmala.ttc", "arial.ttf"),
    "Bengali": ("Nirmala.ttc", "arial.ttf"),
    "Gujarati": ("Nirmala.ttc", "arial.ttf"),
    "Marathi": ("Nirmala.ttc", "arial.ttf"),
    "Punjabi": ("Nirmala.ttc", "arial.ttf"),
}
DEFAULT_FONT_FILES = ("arial.ttf", "tahoma.ttf", "Nirmala.ttc")
TESSERACT_INSTALL_DIRS = (
    Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
    / "Tesseract-OCR",
    Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
    / "Tesseract-OCR",
    Path(os.environ.get("LOCALAPPDATA", ""))
    / "Programs"
    / "Tesseract-OCR",
    Path("C:\\Tesseract-OCR"),
)


@dataclass
class PdfTextBlock:
    bbox: tuple
    text: str
    font_size: float
    color: int
    bold: bool
    translated_text: str = ""


@dataclass
class PdfPage:
    width: float
    height: float
    blocks: list = field(default_factory=list)


def _notify(progress_callback, **event):
    if progress_callback:
        progress_callback(event)


def _text_from_raw_block(block):
    lines = []
    for line in block.get("lines", []):
        line_text = "".join(
            span.get("text", "")
            for span in line.get("spans", [])
        ).strip()
        if line_text:
            lines.append(line_text)

    return " ".join(lines).strip()


def _repair_replacement_characters(text):
    text = re.sub(r"\ufffd([^\ufffd]+)\ufffd", r"‘\1’", text)
    text = re.sub(r"(?<=[a-z])\ufffd(?=[A-Z])", "—", text)
    text = re.sub(r"(?<=\w)\ufffd(?=\w)", "’", text)
    return text


def _needs_ocr(page, raw_blocks):
    selectable_text = " ".join(
        _text_from_raw_block(block)
        for block in raw_blocks
        if block.get("type") == 0
    )
    if not selectable_text:
        return bool(
            page.get_images(full=True)
            or page.get_drawings()
        )

    page_area = max(page.rect.get_area(), 1)

    if len(selectable_text) >= 120:
        return False

    for image in page.get_images(full=True):
        for image_rect in page.get_image_rects(image[0]):
            if image_rect.get_area() / page_area >= 0.5:
                return True

    return False


def _configure_tesseract(language_code):
    configured_executable = os.environ.get("TESSERACT_EXE")
    if configured_executable:
        executable = Path(configured_executable).expanduser()
        if not executable.is_file():
            raise ValueError(
                "Offline OCR cannot find the Tesseract executable at "
                f"'{executable}'. Set TESSERACT_EXE to the full path of "
                "tesseract.exe."
            )
        executables = [executable.resolve()]
    else:
        executable = shutil.which("tesseract")
        executables = [Path(executable).resolve()] if executable else []
        executables.extend(
            install_dir / "tesseract.exe"
            for install_dir in TESSERACT_INSTALL_DIRS
        )

    tessdata_override = os.environ.get("TESSDATA_PREFIX")
    for executable in executables:
        if not executable.is_file():
            continue

        tessdata_dirs = []
        if tessdata_override:
            tessdata_dirs.append(Path(tessdata_override).expanduser())
        tessdata_dirs.extend((
            executable.parent / "tessdata",
            executable.parent.parent / "share" / "tessdata",
        ))

        tessdata = next(
            (
                directory
                for directory in tessdata_dirs
                if (directory / f"{language_code}.traineddata").is_file()
            ),
            None
        )
        if tessdata is None:
            continue

        executable = executable.resolve()
        tessdata = tessdata.resolve()
        executable_dir = str(executable.parent)
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        if os.path.normcase(executable_dir) not in {
            os.path.normcase(entry) for entry in path_entries if entry
        }:
            os.environ["PATH"] = os.pathsep.join(
                [executable_dir] + [entry for entry in path_entries if entry]
            )
        os.environ["TESSDATA_PREFIX"] = str(tessdata)
        return tessdata

    available_executables = [
        executable for executable in executables if executable.is_file()
    ]
    if not available_executables:
        raise ValueError(
            "This PDF page requires offline OCR, but Tesseract is not "
            "installed or discoverable. Install the Windows Tesseract OCR "
            "engine (the UB Mannheim installer uses "
            r"'C:\Program Files\Tesseract-OCR\tesseract.exe'), or set "
            "TESSERACT_EXE to the full path of tesseract.exe."
        )

    expected_data = (
        available_executables[0].parent
        / "tessdata"
        / f"{language_code}.traineddata"
    )
    raise ValueError(
        "This PDF page requires offline OCR, but the local Tesseract "
        f"language file '{language_code}.traineddata' is missing. Install "
        f"that language's traineddata file in '{expected_data.parent}', "
        "or set TESSDATA_PREFIX to the directory containing it."
    )


def _run_ocr(page, source_language, full_page):
    language_code = OCR_LANGUAGE_CODES[source_language]
    tessdata = _configure_tesseract(language_code)

    try:
        text_page = page.get_textpage_ocr(
            language=language_code,
            dpi=250,
            full=full_page,
            tessdata=str(tessdata)
        )
    except Exception as error:
        raise ValueError(
            "Offline OCR failed using local Tesseract and the "
            f"'{language_code}' language data: {error}"
        ) from error

    return page.get_text("dict", textpage=text_page, sort=True)


def _blocks_from_raw(raw_blocks):
    blocks = []

    for raw_block in raw_blocks:
        if raw_block.get("type") != 0:
            continue

        text = _text_from_raw_block(raw_block)
        if not text:
            continue

        text = _repair_replacement_characters(text)
        if "\ufffd" in text:
            raise ValueError(
                "The PDF contains text characters that could not be "
                "recovered from its encoding."
            )

        spans = [
            span
            for line in raw_block.get("lines", [])
            for span in line.get("spans", [])
            if span.get("text", "").strip()
        ]
        colors = Counter()
        for span in spans:
            colors[span.get("color", 0)] += len(span.get("text", ""))

        font_size = max(
            (span.get("size", 11.0) for span in spans),
            default=11.0
        )
        bold = any(
            "bold" in span.get("font", "").lower()
            or span.get("flags", 0) & 16
            for span in spans
        )

        blocks.append(PdfTextBlock(
            bbox=tuple(raw_block["bbox"]),
            text=text,
            font_size=font_size,
            color=colors.most_common(1)[0][0] if colors else 0,
            bold=bold
        ))

    return blocks


def extract_pdf(file_path, source_language, progress_callback=None):
    """Extract selectable PDF text and run OCR only on image-only pages."""
    extraction_seconds = 0.0
    ocr_seconds = 0.0

    with fitz.open(file_path) as document:
        total_pages = len(document)
        _notify(
            progress_callback,
            stage="extracting",
            progress=2,
            completed=0,
            total=total_pages,
            pages_completed=0,
            total_pages=total_pages,
            timings_seconds={}
        )

        raw_pages = []
        for page_number, page in enumerate(document, start=1):
            page_started = time.perf_counter()
            raw_blocks = page.get_text("dict", sort=True)["blocks"]
            extraction_seconds += time.perf_counter() - page_started
            needs_full_ocr = not any(
                block.get("type") == 0
                and _text_from_raw_block(block).strip()
                for block in raw_blocks
            )

            page_requires_ocr = _needs_ocr(page, raw_blocks)
            if page_requires_ocr:
                ocr_started = time.perf_counter()
                raw_blocks = _run_ocr(
                    page,
                    source_language,
                    full_page=needs_full_ocr
                )["blocks"]
                ocr_seconds += time.perf_counter() - ocr_started
                if not any(
                    block.get("type") == 0
                    and _text_from_raw_block(block).strip()
                    for block in raw_blocks
                ):
                    raise ValueError(
                        f"Offline OCR found no readable text on page "
                        f"{page_number}."
                    )

            if any(
                "\ufffd" in _repair_replacement_characters(
                    _text_from_raw_block(block)
                )
                for block in raw_blocks
                if block.get("type") == 0
            ):
                ocr_started = time.perf_counter()
                raw_blocks = _run_ocr(
                    page,
                    source_language,
                    full_page=True
                )["blocks"]
                ocr_seconds += time.perf_counter() - ocr_started

            raw_pages.append((page.rect.width, page.rect.height, raw_blocks))
            _notify(
                progress_callback,
                stage="extracting",
                progress=2 + 10 * page_number / max(total_pages, 1),
                completed=page_number,
                total=total_pages,
                pages_completed=page_number,
                total_pages=total_pages,
                timings_seconds={
                    "text_extraction": round(extraction_seconds, 3),
                    "ocr": round(ocr_seconds, 3)
                }
            )

    structure_started = time.perf_counter()
    pages = []
    total_pages = len(raw_pages)
    _notify(
        progress_callback,
        stage="detecting_structure",
        progress=13,
        completed=0,
        total=total_pages,
        pages_completed=0,
        total_pages=total_pages,
        timings_seconds={
            "text_extraction": round(extraction_seconds, 3),
            "ocr": round(ocr_seconds, 3)
        }
    )

    for page_number, (width, height, raw_blocks) in enumerate(
        raw_pages,
        start=1
    ):
        blocks = _blocks_from_raw(raw_blocks)
        pages.append(PdfPage(width=width, height=height, blocks=blocks))
        _notify(
            progress_callback,
            stage="detecting_structure",
            progress=13 + 4 * page_number / max(total_pages, 1),
            completed=page_number,
            total=total_pages,
            pages_completed=page_number,
            total_pages=total_pages,
            timings_seconds={
                "text_extraction": round(extraction_seconds, 3),
                "structure_detection": round(
                    time.perf_counter() - structure_started,
                    3
                ),
                "ocr": round(ocr_seconds, 3)
            }
        )

    if not any(page.blocks for page in pages):
        raise ValueError(
            "No readable text was found. Scanned pages require local "
            "Tesseract OCR with the source-language data installed."
        )

    return pages


def extract_docx(file_path):
    """Extract paragraphs from a Word document."""
    document = Document(file_path)
    return [paragraph.text for paragraph in document.paragraphs]


def _iter_pptx_paragraphs(shapes):
    """Yield editable paragraphs from shapes, tables, and nested groups."""
    for shape in shapes:
        if shape.shape_type == 6:  # GROUP
            yield from _iter_pptx_paragraphs(shape.shapes)
        if getattr(shape, "has_text_frame", False):
            for paragraph in shape.text_frame.paragraphs:
                yield paragraph
        if getattr(shape, "has_table", False):
            for row in shape.table.rows:
                for cell in row.cells:
                    for paragraph in cell.text_frame.paragraphs:
                        yield paragraph
        if getattr(shape, "has_chart", False):
            chart = shape.chart
            if chart.has_title:
                for paragraph in chart.chart_title.text_frame.paragraphs:
                    yield paragraph
            for axis in (chart.category_axis, chart.value_axis):
                try:
                    if axis.has_title:
                        for paragraph in axis.axis_title.text_frame.paragraphs:
                            yield paragraph
                except (AttributeError, ValueError):
                    pass


def _pptx_paragraph_text(paragraph):
    return "".join(run.text for run in paragraph.runs)


def _set_pptx_paragraph_text(paragraph, translated):
    """Keep the first run's formatting and clear remaining original text."""
    runs = paragraph.runs
    if runs:
        runs[0].text = translated
        for run in runs[1:]:
            run.text = ""
    elif translated:
        paragraph.add_run().text = translated


def translate_pptx(file_path, source_language, target_language,
                   progress_callback=None):
    """Translate editable PowerPoint text while preserving the source deck."""
    try:
        from pptx import Presentation
    except ImportError as error:
        raise ValueError("PowerPoint support requires the python-pptx package.") from error

    try:
        presentation = Presentation(file_path)
    except Exception as error:
        raise ValueError("The PowerPoint file is invalid, corrupted, or password-protected.") from error

    slide_count = len(presentation.slides)
    if not slide_count:
        raise ValueError("The PowerPoint presentation has no slides.")

    paragraphs = []
    paragraph_slide_numbers = []
    for slide_number, slide in enumerate(presentation.slides, 1):
        items = list(_iter_pptx_paragraphs(slide.shapes))
        # Notes are included only when present and remain in the presentation package.
        try:
            notes_frame = slide.notes_slide.notes_text_frame
            if notes_frame:
                items.extend(notes_frame.paragraphs)
        except (AttributeError, KeyError, ValueError):
            pass
        paragraphs.extend(items)
        paragraph_slide_numbers.extend([slide_number] * len(items))
        _notify(progress_callback, stage="extracting", progress=3 + 9 * slide_number / slide_count,
                completed=slide_number, total=slide_count, pages_completed=slide_number,
                total_pages=slide_count, current_slide=slide_number)

    originals = [_pptx_paragraph_text(p).strip() for p in paragraphs]
    unique = list(dict.fromkeys(text for text in originals if text))
    preserved_count = sum(
        not any(character.isalpha() for character in text)
        for text in unique
    )
    slide_by_text = {}
    for text, slide_number in zip(originals, paragraph_slide_numbers):
        if text:
            slide_by_text.setdefault(text, set()).add(slide_number)
    if not unique:
        raise ValueError("No readable text was found in the presentation.")

    started = time.perf_counter()
    initial_segment = next(
        (index for index, text in enumerate(unique, 1)
         if any(character.isalpha() for character in text)),
        len(unique) + 1
    )
    initial_text = unique[initial_segment - 1] if initial_segment <= len(unique) else ""
    initial_slide = min(slide_by_text.get(initial_text, {slide_count}))

    _notify(
        progress_callback,
        stage="translating",
        progress=17,
        completed=preserved_count,
        total=len(unique),
        segments_completed=preserved_count,
        total_segments=len(unique),
        segments_preserved=preserved_count,
        pages_completed=slide_count,
        total_pages=slide_count,
        current_slide=initial_slide,
        current_segment=initial_segment
    )

    def report(done, total_chunks, completed_texts, total_texts):
        completed_texts = set(completed_texts)
        current_segment = next(
            (
                index
                for index, text in enumerate(unique, 1)
                if text not in completed_texts
            ),
            total_texts
        )
        current_text = unique[current_segment - 1] if unique else ""
        current_slide = min(slide_by_text.get(current_text, {slide_count}))
        _notify(progress_callback, stage="translating",
                progress=17 + 55 * done / max(total_chunks, 1),
                completed=len(completed_texts), total=total_texts,
                segments_completed=len(completed_texts), total_segments=total_texts,
                segments_preserved=preserved_count,
                pages_completed=slide_count, total_pages=slide_count,
                current_slide=current_slide, current_segment=current_segment,
                timings_seconds={"translation": round(time.perf_counter() - started, 3)})
    translations = translate_texts(unique, source_language, target_language,
                                   batch_size=DOCUMENT_BATCH_SIZE,
                                   progress_callback=report,
                                   preserve_non_alpha=True,
                                   context_by_text={
                                       text: "slides=" + ",".join(
                                           str(number) for number in
                                           sorted(slide_by_text[text])
                                       )
                                       for text in unique
                                   })
    mapping = dict(zip(unique, translations))
    for paragraph, original in zip(paragraphs, originals):
        if original:
            _set_pptx_paragraph_text(paragraph, mapping[original])

    return presentation


def save_pptx(presentation, output_path):
    try:
        presentation.save(output_path)
    except Exception as error:
        raise ValueError("The translated PowerPoint could not be exported.") from error


def translate_document_text(
    paragraphs,
    source_language,
    target_language,
    progress_callback=None
):
    """Translate unique non-empty paragraphs in local model batches."""
    unique_paragraphs = list(dict.fromkeys(
        paragraph.strip()
        for paragraph in paragraphs
        if paragraph.strip()
    ))
    translated = translate_texts(
        unique_paragraphs,
        source_language,
        target_language,
        batch_size=DOCUMENT_BATCH_SIZE,
        progress_callback=progress_callback
    )
    translation_map = dict(zip(unique_paragraphs, translated))
    return [
        translation_map.get(paragraph.strip(), paragraph)
        if paragraph.strip()
        else paragraph
        for paragraph in paragraphs
    ]


def process_document(
    file_path,
    source_language,
    target_language,
    progress_callback=None
):
    """Translate a supported PDF, DOCX, or PPTX document."""
    extension = Path(file_path).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Only PDF, DOCX, and PPTX files are supported.")

    if extension == ".pdf":
        pages = extract_pdf(
            file_path,
            source_language,
            progress_callback=progress_callback
        )
        text_blocks = [
            block
            for page in pages
            for block in page.blocks
        ]
        unique_texts = list(dict.fromkeys(
            block.text for block in text_blocks
        ))
        translation_started = time.perf_counter()

        def report_translation(
            completed_chunks,
            total_chunks,
            completed_texts,
            total_texts
        ):
            translated_texts = set(completed_texts)
            completed_pages = sum(
                all(
                    block.text in translated_texts
                    for block in page.blocks
                )
                for page in pages
            )
            _notify(
                progress_callback,
                stage="translating",
                progress=17 + 55 * completed_chunks / max(total_chunks, 1),
                completed=len(completed_texts),
                total=total_texts,
                segments_completed=len(completed_texts),
                total_segments=total_texts,
                pages_completed=completed_pages,
                total_pages=len(pages),
                chunks_completed=completed_chunks,
                total_chunks=total_chunks,
                timings_seconds={
                    "translation": round(
                        time.perf_counter() - translation_started,
                        3
                    )
                }
            )

        _notify(
            progress_callback,
            stage="translating",
            progress=17,
            completed=0,
            total=len(unique_texts),
            segments_completed=0,
            total_segments=len(unique_texts),
            pages_completed=0,
            total_pages=len(pages),
            timings_seconds={}
        )
        translations = translate_texts(
            unique_texts,
            source_language,
            target_language,
            batch_size=DOCUMENT_BATCH_SIZE,
            progress_callback=report_translation
        )
        translation_map = dict(zip(unique_texts, translations))

        for block in text_blocks:
            block.translated_text = translation_map[block.text]

        _notify(
            progress_callback,
            stage="translating",
            progress=72,
            completed=len(unique_texts),
            total=len(unique_texts),
            segments_completed=len(unique_texts),
            total_segments=len(unique_texts),
            pages_completed=len(pages),
            total_pages=len(pages),
            timings_seconds={
                "translation": round(
                    time.perf_counter() - translation_started,
                    3
                )
            }
        )
        return pages

    if extension == ".pptx":
        return translate_pptx(file_path, source_language, target_language,
                              progress_callback=progress_callback)

    _notify(
        progress_callback,
        stage="extracting",
        progress=5,
        completed=0,
        total=1,
        pages_completed=0,
        total_pages=1,
        timings_seconds={}
    )
    paragraphs = extract_docx(file_path)
    if not any(paragraph.strip() for paragraph in paragraphs):
        raise ValueError("No readable text was found in the document.")

    _notify(
        progress_callback,
        stage="detecting_structure",
        progress=15,
        completed=1,
        total=1,
        pages_completed=1,
        total_pages=1,
        timings_seconds={}
    )

    translation_started = time.perf_counter()

    def report_docx_translation(
        completed_chunks,
        total_chunks,
        completed_texts,
        total_texts
    ):
        _notify(
            progress_callback,
            stage="translating",
            progress=17 + 55 * completed_chunks / max(total_chunks, 1),
            completed=len(completed_texts),
            total=total_texts,
            segments_completed=len(completed_texts),
            total_segments=total_texts,
            pages_completed=1,
            total_pages=1,
            chunks_completed=completed_chunks,
            total_chunks=total_chunks,
            timings_seconds={
                "translation": round(
                    time.perf_counter() - translation_started,
                    3
                )
            }
        )

    translated_paragraphs = translate_document_text(
        paragraphs,
        source_language,
        target_language,
        progress_callback=report_docx_translation
    )
    _notify(
        progress_callback,
        stage="translating",
        progress=72,
        completed=len(paragraphs),
        total=len(paragraphs),
        segments_completed=len(paragraphs),
        total_segments=len(paragraphs),
        pages_completed=1,
        total_pages=1,
        timings_seconds={
            "translation": round(
                time.perf_counter() - translation_started,
                3
            )
        }
    )
    return translated_paragraphs


def create_docx(translated_paragraphs, output_path):
    """Create a translated Word document."""
    document = Document()
    for paragraph in translated_paragraphs:
        document.add_paragraph(paragraph)
    document.save(output_path)


@lru_cache(maxsize=32)
def _font(font_path):
    return fitz.Font(fontfile=font_path)


@lru_cache(maxsize=128)
def _font_has_glyphs(font_path, characters):
    font = _font(font_path)
    return all(
        character.isspace() or font.has_glyph(ord(character))
        for character in characters
    )


def _font_path_for_text(language, text):
    preferred = FONT_FILES_BY_LANGUAGE.get(
        language,
        DEFAULT_FONT_FILES
    )
    candidates = tuple(dict.fromkeys(
        preferred + DEFAULT_FONT_FILES
    ))

    for filename in candidates:
        font_path = WINDOWS_FONTS_PATH / filename
        if font_path.is_file() and _font_has_glyphs(
            str(font_path),
            text
        ):
            return font_path, filename

    raise ValueError(
        f"No installed local font covers all characters in {language}."
    )


def _layout_rect(page, block, page_blocks):
    x0, y0, x1, y1 = block.bbox
    page_width, page_height = page.rect.width, page.rect.height
    block_width = max(x1 - x0, 1)
    block_center = (x0 + x1) / 2
    page_center = page_width / 2
    centered = (
        abs(block_center - page_center) < page_width * 0.08
        and block_width < page_width * 0.8
    )

    if centered:
        x0, x1 = 34, page_width - 34
    elif block_center < page_center:
        x0 = max(28, x0 - 8)
        x1 = min(page_width * 0.63, page_width - 28)
    else:
        x0 = max(page_width * 0.47, x0 - 8)
        x1 = page_width - 28

    next_top = page_height - 18
    for candidate in page_blocks:
        if candidate is block:
            continue
        candidate_x0, candidate_y0, candidate_x1, _ = candidate.bbox
        if candidate_y0 <= y0:
            continue

        overlap = max(
            0,
            min(block.bbox[2], candidate_x1)
            - max(block.bbox[0], candidate_x0)
        )
        smaller_width = min(
            max(block.bbox[2] - block.bbox[0], 1),
            max(candidate_x1 - candidate_x0, 1)
        )
        if overlap >= smaller_width * 0.12:
            next_top = min(next_top, candidate_y0)

    y1 = max(y1, next_top - 5)
    return fitz.Rect(x0, y0 - 1, x1, min(y1, page_height - 14))


def _alignment_for_block(block, page_width, target_language):
    if target_language in RTL_LANGUAGES:
        return "right"

    center = (block.bbox[0] + block.bbox[2]) / 2
    if abs(center - page_width / 2) < page_width * 0.08:
        return "center"
    return "left"


def _text_color(color):
    return "#{:06x}".format(color & 0xFFFFFF)


def _actual_text_marked_content(document, xref, text):
    stream = document.xref_stream(xref)
    actual_text = (
        "FEFF" + text.encode("utf-16-be").hex().upper()
    ).encode("ascii")
    document.update_stream(
        xref,
        b"/Span << /ActualText <"
        + actual_text
        + b"> >> BDC\n"
        + stream
        + b"\nEMC"
    )


def _render_translated_block(
    scratch_document,
    page,
    block,
    rect,
    language,
    font_filename,
    archive,
    font_name
):
    text = block.translated_text.strip()
    if not text:
        return 1.0

    font_size = max(min(block.font_size, 18), 8)
    align = _alignment_for_block(block, page.rect.width, language)
    direction = (
        "rtl" if language in RTL_LANGUAGES else "ltr"
    )
    bold = "bold" if block.bold else "normal"
    font_css = (
        f"@font-face {{ font-family: '{font_name}'; "
        f"src: url('{font_filename}'); }} "
        "html, body { margin: 0; padding: 0; } "
        f"body {{ font-family: '{font_name}'; font-size: {font_size:.2f}pt; "
        f"font-weight: {bold}; color: {_text_color(block.color)}; "
        f"text-align: {align}; direction: {direction}; "
        "unicode-bidi: plaintext; line-height: 1.16; } "
        "p { margin: 0; padding: 0; }"
    )
    overlay_page = scratch_document.new_page(
        width=max(rect.width, 1),
        height=max(rect.height, 1)
    )
    text_html = "<p>{}</p>".format(html.escape(text))
    spare_height, scale = overlay_page.insert_htmlbox(
        overlay_page.rect,
        text_html,
        css=font_css,
        archive=archive,
        scale_low=0.42
    )

    if spare_height < 0 or scale < 0.42:
        scratch_document.delete_page(-1)
        raise ValueError(
            "Translated text could not fit safely in its original page "
            "area. Reduce the source PDF page size or use a shorter document."
        )

    pixmap = overlay_page.get_pixmap(
        matrix=fitz.Matrix(4, 4),
        alpha=True
    )
    page.insert_image(rect, pixmap=pixmap, overlay=True)
    scratch_document.delete_page(-1)
    return scale


def create_translated_pdf(
    source_path,
    translated_pages,
    output_path,
    target_language,
    progress_callback=None
):
    """Rebuild translated text over the original vector/image page artwork."""
    total_pages = len(translated_pages)
    reconstruction_started = time.perf_counter()
    generation_started = reconstruction_started
    font_files = set()
    scales = []

    _notify(
        progress_callback,
        stage="reconstructing_document",
        progress=74,
        completed=0,
        total=total_pages,
        pages_completed=0,
        total_pages=total_pages,
        timings_seconds={}
    )

    with fitz.open(source_path) as document:
        if len(document) != total_pages:
            raise ValueError(
                "The source PDF changed during translation; please retry."
            )

        archive = fitz.Archive(str(WINDOWS_FONTS_PATH))
        scratch_document = fitz.open()

        for page_index, (page, translated_page) in enumerate(
            zip(document, translated_pages),
            start=1
        ):
            page_blocks = translated_page.blocks
            for block in page_blocks:
                page.add_redact_annot(
                    fitz.Rect(block.bbox),
                    fill=None,
                    cross_out=False
                )
            if page_blocks:
                page.apply_redactions(
                    images=0,
                    graphics=0,
                    text=0
                )

            for block_index, block in enumerate(page_blocks):
                translated_text = block.translated_text.strip()
                if not translated_text:
                    continue

                font_path, font_filename = _font_path_for_text(
                    target_language,
                    translated_text
                )
                font_files.add(str(font_path))
                layout_rect = _layout_rect(
                    page,
                    block,
                    page_blocks
                )
                font_name = f"LinguaVoiceFont{block_index}"
                scale = _render_translated_block(
                    scratch_document,
                    page,
                    block,
                    layout_rect,
                    target_language,
                    font_filename,
                    archive,
                    font_name
                )
                scales.append(scale)

                before_contents = set(page.get_contents())
                remaining_space = page.insert_textbox(
                    layout_rect,
                    translated_text,
                    fontname="LinguaVoiceUnicode",
                    fontfile=str(font_path),
                    fontsize=3.5,
                    align=(
                        2 if target_language in RTL_LANGUAGES else
                        1 if _alignment_for_block(
                            block,
                            page.rect.width,
                            target_language
                        ) == "center" else 0
                    ),
                    render_mode=3
                )
                if remaining_space < 0:
                    raise ValueError(
                        "Translated text could not fit in the PDF's "
                        "searchable text layer."
                    )
                new_contents = set(page.get_contents()) - before_contents
                if target_language in RTL_LANGUAGES:
                    for xref in new_contents:
                        _actual_text_marked_content(
                            document,
                            xref,
                            translated_text
                        )

            _notify(
                progress_callback,
                stage="reconstructing_document",
                progress=74 + 18 * page_index / max(total_pages, 1),
                completed=page_index,
                total=total_pages,
                pages_completed=page_index,
                total_pages=total_pages,
                timings_seconds={
                    "reconstruction": round(
                        time.perf_counter() - reconstruction_started,
                        3
                    )
                },
                minimum_text_scale=round(min(scales), 3) if scales else 1.0
            )

        generation_started = time.perf_counter()
        _notify(
            progress_callback,
            stage="generating_pdf",
            progress=94,
            completed=0,
            total=1,
            pages_completed=total_pages,
            total_pages=total_pages,
            timings_seconds={
                "reconstruction": round(
                    generation_started - reconstruction_started,
                    3
                )
            }
        )
        document.save(
            output_path,
            garbage=4,
            deflate=True
        )

    return {
        "reconstruction_seconds": round(
            generation_started - reconstruction_started,
            3
        ),
        "pdf_generation_seconds": round(
            time.perf_counter() - generation_started,
            3
        ),
        "embedded_font_files": len(font_files),
        "minimum_text_scale": round(min(scales), 3) if scales else 1.0
    }


def create_pdf(translated_paragraphs, output_path):
    """Create a simple PDF for callers that do not have a source PDF."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    document = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch
    )
    styles = getSampleStyleSheet()
    story = []
    for paragraph in translated_paragraphs:
        if paragraph.strip():
            story.append(Paragraph(
                html.escape(paragraph),
                styles["Normal"]
            ))
            story.append(Spacer(1, 12))
    document.build(story)
