import math
import os
from pathlib import Path

import pytest

from app.adapters.bge_m3_embedding import BgeM3EmbeddingModel
from app.ingestion import chunk_presentation, parse_pptx


PPTX_PATH = os.getenv("AI_WORKER_TEST_PPTX_PATH")
RUN_REAL_EMBEDDING = os.getenv("AI_WORKER_RUN_REAL_EMBEDDING") == "1"


@pytest.mark.skipif(
    not PPTX_PATH or not RUN_REAL_EMBEDDING,
    reason="set AI_WORKER_TEST_PPTX_PATH and AI_WORKER_RUN_REAL_EMBEDDING=1",
)
async def test_real_pptx_produces_normalized_bge_m3_embeddings() -> None:
    source = Path(PPTX_PATH).read_bytes()
    presentation = parse_pptx(source)
    chunks = chunk_presentation(presentation)

    vectors = await BgeM3EmbeddingModel("BAAI/bge-m3", "5617a9f").embed(
        [chunk.text for chunk in chunks]
    )

    assert presentation.page_count > 0
    assert chunks
    assert len(vectors) == len(chunks)
    assert all(len(vector) == 1024 for vector in vectors)
    assert all(
        math.sqrt(sum(value * value for value in vector)) == pytest.approx(1.0, abs=1e-5)
        for vector in vectors
    )
