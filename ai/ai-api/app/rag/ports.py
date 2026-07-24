from collections.abc import AsyncIterator, Sequence
from typing import Protocol
from uuid import UUID

from app.captions import CaptionContextResult
from app.rag.models import RagAnswerRequest, RetrievedEvidence, RetrievalResult
from app.retrieval import MaterialChunkHit


class EvidenceRetriever(Protocol):
    async def retrieve(self, request: RagAnswerRequest) -> RetrievalResult: ...


class MaterialRetrievalPort(Protocol):
    async def retrieve(
        self,
        *,
        lesson_id: UUID,
        query_text: str,
        top_k: int,
    ) -> tuple[MaterialChunkHit, ...]: ...


class CaptionContextPort(Protocol):
    def query(self, session_id: str, context_time_ms: int) -> CaptionContextResult: ...


class AnswerModel(Protocol):
    def stream_answer(
        self,
        request: RagAnswerRequest,
        evidence: Sequence[RetrievedEvidence],
    ) -> AsyncIterator[str]: ...
