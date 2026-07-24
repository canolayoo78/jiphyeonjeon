import math
import os
from pathlib import Path

import pytest

from app.adapters.bge_m3_embedding import BgeM3EmbeddingModel
from app.ingestion import chunk_presentation, parse_pptx


PPTX_PATH = os.getenv("AI_WORKER_TEST_PPTX_PATH")
RUN_REAL_EMBEDDING = os.getenv("AI_WORKER_RUN_REAL_EMBEDDING") == "1"
MODEL_REVISION = "5617a9f"


@pytest.mark.skipif(
    not PPTX_PATH or not RUN_REAL_EMBEDDING,
    reason="set AI_WORKER_TEST_PPTX_PATH and AI_WORKER_RUN_REAL_EMBEDDING=1",
)
async def test_real_pptx_produces_normalized_bge_m3_embeddings() -> None:
    import torch

    device = os.getenv("AI_WORKER_EMBEDDING_DEVICE", "cuda")
    batch_size = int(os.getenv("AI_WORKER_EMBEDDING_BATCH_SIZE", "4"))
    assert device.startswith("cuda"), "real embedding smoke must exercise CUDA"
    assert torch.cuda.is_available(), "CUDA-enabled PyTorch and an NVIDIA GPU are required"
    torch.cuda.reset_peak_memory_stats(device)
    baseline_memory_mib = torch.cuda.memory_allocated(device) / 1024**2

    source = Path(PPTX_PATH).read_bytes()
    presentation = parse_pptx(source)
    chunks = chunk_presentation(presentation)

    vectors = await BgeM3EmbeddingModel(
        "BAAI/bge-m3",
        MODEL_REVISION,
        device=device,
        batch_size=batch_size,
    ).embed([chunk.text for chunk in chunks])
    torch.cuda.synchronize(device)
    peak_memory_mib = torch.cuda.max_memory_allocated(device) / 1024**2
    peak_reserved_mib = torch.cuda.max_memory_reserved(device) / 1024**2

    assert presentation.page_count > 0
    assert chunks
    assert peak_memory_mib > baseline_memory_mib
    assert len(vectors) == len(chunks)
    assert all(len(vector) == 1024 for vector in vectors)
    assert all(
        math.sqrt(sum(value * value for value in vector)) == pytest.approx(1.0, abs=1e-5)
        for vector in vectors
    )
    print(
        f"pptx={Path(PPTX_PATH).name} pages={presentation.page_count} chunks={len(chunks)} "
        f"vectors={len(vectors)} device={torch.cuda.get_device_name(device)} "
        f"torch={torch.__version__} cuda={torch.version.cuda} revision={MODEL_REVISION} "
        f"cuda_peak_allocated_mib={peak_memory_mib:.1f} "
        f"cuda_peak_reserved_mib={peak_reserved_mib:.1f}"
    )
