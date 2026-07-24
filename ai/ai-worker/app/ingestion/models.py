from dataclasses import dataclass
from typing import Literal


BlockKind = Literal["text", "table", "notes"]


@dataclass(frozen=True, slots=True)
class ContentBlock:
    page: int
    order: int
    kind: BlockKind
    text: str


@dataclass(frozen=True, slots=True)
class ParsedPresentation:
    page_count: int
    blocks: tuple[ContentBlock, ...]


@dataclass(frozen=True, slots=True)
class MaterialChunk:
    chunk_index: int
    page: int
    text: str
    content_hash: str
