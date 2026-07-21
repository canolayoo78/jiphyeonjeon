from __future__ import annotations

import asyncio
import audioop
import base64
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import websockets

from app.stt.engine import SttStreamContext
from app.stt.providers.segmented import SegmentedStreamingEngine
from app.audio.segmentation import SpeechSegment

_REALTIME_SAMPLE_RATE = 24_000


class OpenAiRealtimeStreamingEngine(SegmentedStreamingEngine):
    """OpenAI transcription session with client-side VAD and serial segment commits."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        delay: str = "low",
        url: str = "wss://api.openai.com/v1/realtime?intent=transcription",
        segment_timeout_s: float = 20.0,
        connect: Callable[..., Any] = websockets.connect,
    ) -> None:
        super().__init__("openai-realtime")
        if not api_key.strip():
            raise ValueError("OPENAI_API_KEY is required for openai-realtime")
        self._api_key = api_key
        self._model = model
        if delay not in {"minimal", "low", "medium", "high", "xhigh"}:
            raise ValueError(f"unsupported OpenAI transcription delay: {delay}")
        self._delay = delay
        self._url = url
        self._segment_timeout_s = segment_timeout_s
        self._connect = connect
        self._ws: Any | None = None

    async def _transcribe(
        self, segment: SpeechSegment, context: SttStreamContext
    ) -> AsyncIterator[str]:
        ws = await self._ensure_connected(context.language)
        pcm24, _ = audioop.ratecv(
            segment.pcm, 2, 1, segment.sample_rate, _REALTIME_SAMPLE_RATE, None
        )
        await ws.send(
            json.dumps(
                {
                    "type": "input_audio_buffer.append",
                    "audio": base64.b64encode(pcm24).decode("ascii"),
                }
            )
        )
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))

        emitted = ""
        item_id: str | None = None
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=self._segment_timeout_s)
            event = json.loads(raw)
            event_type = event.get("type")
            if event_type == "input_audio_buffer.committed":
                item_id = event.get("item_id")
                continue
            if item_id is not None and event.get("item_id") not in {None, item_id}:
                continue
            if event_type == "conversation.item.input_audio_transcription.delta":
                delta = event.get("delta", "")
                emitted += delta
                yield delta
            elif event_type == "conversation.item.input_audio_transcription.completed":
                transcript = event.get("transcript", "")
                if not emitted:
                    yield transcript
                elif transcript.startswith(emitted):
                    yield transcript[len(emitted) :]
                return
            elif event_type == "error":
                raise RuntimeError(f"OpenAI Realtime transcription error: {event.get('error', event)}")

    async def _ensure_connected(self, language: str) -> Any:
        if self._ws is not None:
            return self._ws
        self._ws = await self._connect(
            self._url,
            additional_headers={"Authorization": f"Bearer {self._api_key}"},
        )
        await self._ws.send(
            json.dumps(
                {
                    "type": "session.update",
                    "session": {
                        "type": "transcription",
                        "audio": {
                            "input": {
                                "format": {"type": "audio/pcm", "rate": _REALTIME_SAMPLE_RATE},
                                "transcription": {
                                    "model": self._model,
                                    "language": language.split("-", 1)[0],
                                    "delay": self._delay,
                                },
                                "turn_detection": None,
                            }
                        },
                    },
                }
            )
        )
        return self._ws

    async def _close_provider(self) -> None:
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
