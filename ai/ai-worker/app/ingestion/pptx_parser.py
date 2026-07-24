from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath
from zipfile import BadZipFile, ZipFile, ZipInfo

from pptx import Presentation

from app.ingestion.models import ContentBlock, ParsedPresentation


_READ_BLOCK_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class PptxValidationLimits:
    source_max_bytes: int = 50 * 1024 * 1024
    uncompressed_max_bytes: int = 200 * 1024 * 1024
    entry_max_count: int = 10_000


def parse_pptx(
    source: bytes,
    *,
    limits: PptxValidationLimits = PptxValidationLimits(),
) -> ParsedPresentation:
    """Validate and parse an in-memory PPTX without extracting files to disk."""
    _validate_limits(limits)
    if not source:
        raise ValueError("PPTX source is empty")
    if len(source) > limits.source_max_bytes:
        raise ValueError("PPTX source exceeds the configured size limit")

    _validate_zip_package(source, limits)
    try:
        presentation = Presentation(BytesIO(source))
    except (BadZipFile, KeyError, OSError, ValueError) as exc:
        raise ValueError("invalid PPTX package") from exc

    blocks: list[ContentBlock] = []
    for page, slide in enumerate(presentation.slides, start=1):
        order = 0
        for shape in slide.shapes:
            if getattr(shape, "has_table", False):
                text = _table_text(shape.table)
                kind = "table"
            elif getattr(shape, "has_text_frame", False):
                text = _text_frame_text(shape.text_frame)
                kind = "text"
            else:
                continue
            if text:
                blocks.append(ContentBlock(page=page, order=order, kind=kind, text=text))
                order += 1

        notes_text = _notes_text(slide)
        if notes_text:
            blocks.append(ContentBlock(page=page, order=order, kind="notes", text=notes_text))

    return ParsedPresentation(page_count=len(presentation.slides), blocks=tuple(blocks))


def _validate_limits(limits: PptxValidationLimits) -> None:
    if min(
        limits.source_max_bytes,
        limits.uncompressed_max_bytes,
        limits.entry_max_count,
    ) <= 0:
        raise ValueError("PPTX validation limits must be positive")


def _validate_zip_package(source: bytes, limits: PptxValidationLimits) -> None:
    try:
        with ZipFile(BytesIO(source)) as archive:
            entries = archive.infolist()
            if len(entries) > limits.entry_max_count:
                raise ValueError("PPTX ZIP contains too many entries")

            declared_total = 0
            for entry in entries:
                _validate_entry(entry)
                declared_total += entry.file_size
                if declared_total > limits.uncompressed_max_bytes:
                    raise ValueError("PPTX ZIP exceeds the uncompressed size limit")

            actual_total = 0
            for entry in entries:
                if entry.is_dir():
                    continue
                with archive.open(entry) as member:
                    while chunk := member.read(_READ_BLOCK_BYTES):
                        actual_total += len(chunk)
                        if actual_total > limits.uncompressed_max_bytes:
                            raise ValueError("PPTX ZIP exceeds the uncompressed size limit")
    except BadZipFile as exc:
        raise ValueError("invalid PPTX ZIP package") from exc


def _validate_entry(entry: ZipInfo) -> None:
    if entry.flag_bits & 0x1:
        raise ValueError("encrypted PPTX ZIP entries are not supported")

    raw_name = entry.filename
    normalized_name = raw_name.replace("\\", "/")
    posix_path = PurePosixPath(normalized_name)
    windows_path = PureWindowsPath(raw_name)
    if (
        not raw_name
        or "\x00" in raw_name
        or posix_path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or ".." in posix_path.parts
    ):
        raise ValueError("PPTX ZIP contains an unsafe entry path")


def _text_frame_text(text_frame: object) -> str:
    paragraphs = (
        _normalize_text(paragraph.text)
        for paragraph in getattr(text_frame, "paragraphs", ())
    )
    return "\n".join(text for text in paragraphs if text)


def _table_text(table: object) -> str:
    rows: list[str] = []
    for row in getattr(table, "rows", ()):
        cells = [_normalize_text(cell.text) for cell in row.cells]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _notes_text(slide: object) -> str:
    try:
        text_frame = slide.notes_slide.notes_text_frame
    except (AttributeError, KeyError):
        return ""
    return _text_frame_text(text_frame) if text_frame is not None else ""


def _normalize_text(value: str) -> str:
    return " ".join(value.split())
