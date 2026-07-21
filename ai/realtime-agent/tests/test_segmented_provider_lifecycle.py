from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from app.stt.engine import AudioChunk, SttStreamContext
from app.stt.providers.segmented import SegmentedStreamingEngine
from app.audio.segmentation import SpeechSegment


class FailingSegmentedEngine(SegmentedStreamingEngine):
    def __init__(self) -> None:
        super().__init__("failing")

    async def _transcribe(
        self, segment: SpeechSegment, context: SttStreamContext
    ) -> AsyncIterator[str]:
        del segment, context
        raise RuntimeError("provider failed")
        yield


async def test_provider_failure_terminates_event_stream_without_completion() -> None:
    engine = FailingSegmentedEngine()
    await engine.start_stream(SttStreamContext("session-1", "instructor:1"))
    await engine._segments.put(SpeechSegment(b"\0\0" * 320, 16_000, 0, 20))
    await engine._segments.put(object())

    events = engine.events()
    warning = await anext(events)
    assert warning.code == "PROVIDER_ERROR"  # type: ignore[union-attr]
    with pytest.raises(RuntimeError, match="provider failed"):
        await anext(events)
    with pytest.raises(RuntimeError, match="provider failed"):
        await engine.push_audio(AudioChunk(b"\0\0" * 320, 16_000, 1, 40))
    await engine.close()
