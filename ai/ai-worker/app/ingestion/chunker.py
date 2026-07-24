from __future__ import annotations

from collections import defaultdict
from hashlib import sha256

from app.ingestion.models import MaterialChunk, ParsedPresentation


def chunk_presentation(
    presentation: ParsedPresentation,
    *,
    max_chars: int = 1_200,
) -> tuple[MaterialChunk, ...]:
    """Build deterministic chunks without joining content from different slides."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    page_blocks: dict[int, list[str]] = defaultdict(list)
    for block in sorted(presentation.blocks, key=lambda item: (item.page, item.order)):
        text = _normalize_text(block.text)
        if text:
            page_blocks[block.page].append(text)

    chunks: list[MaterialChunk] = []
    for page in sorted(page_blocks):
        for text in _split_page(page_blocks[page], max_chars):
            chunk_index = len(chunks)
            chunks.append(
                MaterialChunk(
                    chunk_index=chunk_index,
                    page=page,
                    text=text,
                    content_hash=_content_hash(page, text),
                )
            )
    return tuple(chunks)


def _split_page(blocks: list[str], max_chars: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for block in blocks:
        for piece in _split_long_text(block, max_chars):
            candidate = f"{current}\n{piece}" if current else piece
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks


def _split_long_text(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    remaining = text
    while len(remaining) > max_chars:
        split_at = remaining.rfind(" ", 0, max_chars + 1)
        if split_at <= 0:
            split_at = max_chars
        pieces.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        pieces.append(remaining)
    return pieces


def _content_hash(page: int, text: str) -> str:
    return sha256(f"page={page}\n{text}".encode()).hexdigest()


def _normalize_text(value: str) -> str:
    return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.split())
