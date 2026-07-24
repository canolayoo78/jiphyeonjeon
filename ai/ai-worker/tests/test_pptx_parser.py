from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest
from pptx import Presentation
from pptx.util import Inches

from app.ingestion import PptxValidationLimits, parse_pptx


def _presentation_bytes() -> bytes:
    presentation = Presentation()
    first = presentation.slides.add_slide(presentation.slide_layouts[6])
    text_box = first.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1))
    text_box.text_frame.text = "  first   title  "
    table = first.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(4), Inches(2)).table
    table.cell(0, 0).text = "header A"
    table.cell(0, 1).text = "header B"
    table.cell(1, 0).text = "value A"
    table.cell(1, 1).text = "value B"
    first.notes_slide.notes_text_frame.text = "speaker   note"

    second = presentation.slides.add_slide(presentation.slide_layouts[6])
    second.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text = "second"

    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def _zip_bytes(entries: list[tuple[ZipInfo | str, bytes]]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def test_extracts_text_tables_and_notes_in_stable_page_order() -> None:
    parsed = parse_pptx(_presentation_bytes())

    assert parsed.page_count == 2
    assert [(block.page, block.order, block.kind, block.text) for block in parsed.blocks] == [
        (1, 0, "text", "first title"),
        (1, 1, "table", "header A | header B\nvalue A | value B"),
        (1, 2, "notes", "speaker note"),
        (2, 0, "text", "second"),
    ]


def test_rejects_empty_source_and_invalid_limit_configuration() -> None:
    with pytest.raises(ValueError, match="empty"):
        parse_pptx(b"")
    with pytest.raises(ValueError, match="positive"):
        parse_pptx(b"anything", limits=PptxValidationLimits(source_max_bytes=0))


def test_rejects_source_uncompressed_and_entry_count_limits() -> None:
    source = _presentation_bytes()
    with pytest.raises(ValueError, match="configured size"):
        parse_pptx(source, limits=PptxValidationLimits(source_max_bytes=len(source) - 1))
    with pytest.raises(ValueError, match="uncompressed"):
        parse_pptx(source, limits=PptxValidationLimits(uncompressed_max_bytes=1))
    with pytest.raises(ValueError, match="too many entries"):
        parse_pptx(source, limits=PptxValidationLimits(entry_max_count=1))


@pytest.mark.parametrize("entry_name", ["../escape", "/absolute", "C:\\escape", "a/../../b"])
def test_rejects_unsafe_zip_entry_paths(entry_name: str) -> None:
    source = _zip_bytes([(entry_name, b"unsafe")])

    with pytest.raises(ValueError, match="unsafe entry path"):
        parse_pptx(source)


def test_rejects_encrypted_zip_entry_flag() -> None:
    source = bytearray(_zip_bytes([("ppt/presentation.xml", b"encrypted")]))
    local_header = source.index(b"PK\x03\x04")
    central_header = source.index(b"PK\x01\x02")
    source[local_header + 6] |= 0x1
    source[central_header + 8] |= 0x1

    with pytest.raises(ValueError, match="encrypted"):
        parse_pptx(bytes(source))
