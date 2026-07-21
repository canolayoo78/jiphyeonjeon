from __future__ import annotations

import audioop

from app.stt.engine import AudioChunk


def normalize_mono_pcm16(chunk: AudioChunk, target_rate: int = 16_000) -> bytes:
    pcm = chunk.pcm
    if chunk.num_channels == 2:
        pcm = audioop.tomono(pcm, 2, 0.5, 0.5)
    elif chunk.num_channels != 1:
        raise ValueError(f"unsupported channel count: {chunk.num_channels}")
    if chunk.sample_rate != target_rate:
        pcm, _ = audioop.ratecv(pcm, 2, 1, chunk.sample_rate, target_rate, None)
    return pcm
