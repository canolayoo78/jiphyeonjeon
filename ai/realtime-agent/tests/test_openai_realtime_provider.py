from __future__ import annotations

import json
import pytest

from app.stt.engine import SttStreamContext
from app.stt.providers.openai_realtime import OpenAiRealtimeStreamingEngine
from app.audio.segmentation import SpeechSegment


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.responses = iter([
            json.dumps({"type": "input_audio_buffer.committed", "item_id": "item-current"}),
            json.dumps({
                "type": "conversation.item.input_audio_transcription.delta",
                "item_id": "item-old",
                "delta": "이전 발화",
            }),
            json.dumps({
                "type": "conversation.item.input_audio_transcription.delta",
                "item_id": "item-current",
                "delta": "안녕",
            }),
            json.dumps({
                "type": "conversation.item.input_audio_transcription.delta",
                "item_id": "item-current",
                "delta": " 하세요",
            }),
            json.dumps({
                "type": "conversation.item.input_audio_transcription.completed",
                "item_id": "item-current",
                "transcript": "안녕 하세요!",
            }),
        ])

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    async def recv(self) -> str:
        return next(self.responses)

    async def close(self) -> None:
        pass


async def test_uses_transcription_session_and_preserves_delta_whitespace() -> None:
    socket = FakeWebSocket()
    calls: list[tuple[str, dict]] = []

    async def connect(url: str, **kwargs):
        calls.append((url, kwargs))
        return socket

    engine = OpenAiRealtimeStreamingEngine("secret", "gpt-realtime-whisper", connect=connect)
    segment = SpeechSegment(b"\x00\x00" * 320, 16_000, 0, 20)
    deltas = [text async for text in engine._transcribe(
        segment, SttStreamContext("session-1", "instructor:1")
    )]

    assert deltas == ["안녕", " 하세요", "!"]
    assert calls[0][0].endswith("?intent=transcription")
    assert calls[0][1]["additional_headers"] == {"Authorization": "Bearer secret"}
    assert socket.sent[0]["session"]["type"] == "transcription"
    assert socket.sent[0]["session"]["audio"]["input"]["turn_detection"] is None
    assert socket.sent[0]["session"]["audio"]["input"]["transcription"] == {
        "model": "gpt-realtime-whisper",
        "language": "ko",
        "delay": "low",
    }
    assert socket.sent[-1] == {"type": "input_audio_buffer.commit"}


def test_rejects_missing_api_key_before_job_start() -> None:
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAiRealtimeStreamingEngine("", "gpt-realtime-whisper")


def test_rejects_unknown_transcription_delay() -> None:
    with pytest.raises(ValueError, match="unsupported OpenAI transcription delay"):
        OpenAiRealtimeStreamingEngine("secret", "gpt-realtime-whisper", delay="fast")
