"""OpenAI Realtime API(session.type="transcription") 연동.

server VAD가 아니라 이 프로젝트의 VadSegmenter로 자른 발화 세그먼트를 수동으로
append+commit한다 — Nemotron/CLOVA와 똑같은 발화 경계라야 세 엔진 성능을 공정하게
비교할 수 있기 때문. 커밋마다 새 conversation item이 생기고 delta/completed 이벤트로
전사 결과가 오는데, item_id를 우리 세그먼트와 명시적으로 매칭하는 대신 세그먼트
처리를 asyncio.Lock으로 완전히 직렬화해서(한 번에 커밋 하나만 진행) 지금 받는
이벤트가 항상 "현재 처리 중인 세그먼트" 것이라고 보장한다.

실키로 연동 검증 완료(2026-07-21): 연결은 반드시 `?intent=transcription` 쿼리로 해야
`realtime.transcription_session`이 열린다(`?model=...`로 붙으면 일반 대화형 realtime
세션이 되어 이후 `session.update(type=transcription)`가 거부됨). `session.update`에서
`turn_detection`을 생략하면 실제로 `null`이 되어 서버가 자동으로 턴을 커밋하지 않는다
(확인됨 — 별도 처리 불필요).
"""
import asyncio
import base64
import json
import logging

import websockets
from livekit import rtc

from app.config import Settings
from app.stt.audio_utils import frame_to_mono16k_pcm, resample_pcm16
from app.stt.redis_publisher import TranscriptPublisher
from app.stt.text_format import split_into_lines
from app.stt.vad_segmenter import SpeechSegment, VadSegmenter

logger = logging.getLogger(__name__)

_TARGET_SAMPLE_RATE = 16000
_REALTIME_SAMPLE_RATE = 24000  # Realtime API의 pcm16 입력이 요구하는 고정 sample rate
_WS_URL = "wss://api.openai.com/v1/realtime"
_SEGMENT_TIMEOUT_S = 20.0


class GptRealtimeSttEngine:
    ENGINE_ID = "gpt_realtime"

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.openai_api_key
        self._model = settings.openai_realtime_model
        self._segmenter = VadSegmenter(sample_rate=_TARGET_SAMPLE_RATE)
        self._publisher = TranscriptPublisher(
            settings.redis_url,
            f"{settings.redis_stream_key_prefix}:{settings.stt_room}:{self.ENGINE_ID}",
        )
        self._ws: websockets.WebSocketClientProtocol | None = None
        self._connect_lock = asyncio.Lock()
        # 커밋은 한 번에 하나씩만 진행한다 — 그래야 리더 루프가 받는 delta/completed가
        # 항상 지금 처리 중인 세그먼트 것이라고 보장할 수 있다(item_id 매칭 생략).
        self._segment_lock = asyncio.Lock()
        self._reader_task: asyncio.Task | None = None
        self._current_segment_queue: asyncio.Queue | None = None

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None:
        pcm = frame_to_mono16k_pcm(frame, _TARGET_SAMPLE_RATE)
        for segment in self._segmenter.push(pcm):
            asyncio.create_task(self._transcribe_and_publish(participant_identity, segment))

    async def _ensure_connected(self) -> None:
        if self._ws is not None:
            return
        async with self._connect_lock:
            if self._ws is not None:
                return
            # 반드시 intent=transcription으로 붙어야 realtime.transcription_session이 열린다.
            # model= 쿼리로 붙으면(일반 대화형 realtime 세션) 이후 session.update(type=transcription)가
            # "Passing a transcription session update to a realtime session is not allowed"로 거부된다.
            ws = await websockets.connect(
                f"{_WS_URL}?intent=transcription",
                additional_headers={"Authorization": f"Bearer {self._api_key}"},
            )
            await ws.send(json.dumps({
                "type": "session.update",
                "session": {
                    "type": "transcription",
                    "audio": {
                        "input": {
                            "format": {"type": "audio/pcm", "rate": _REALTIME_SAMPLE_RATE},
                            "transcription": {"model": self._model},
                        }
                    },
                },
            }))
            self._ws = ws
            self._reader_task = asyncio.create_task(self._reader_loop(ws))

    async def _reader_loop(self, ws: "websockets.WebSocketClientProtocol") -> None:
        try:
            async for raw in ws:
                event = json.loads(raw)
                queue = self._current_segment_queue
                event_type = event.get("type")
                if event_type == "conversation.item.input_audio_transcription.delta":
                    if queue is not None:
                        await queue.put(("delta", event.get("delta", "")))
                elif event_type == "conversation.item.input_audio_transcription.completed":
                    if queue is not None:
                        await queue.put(("completed", event.get("transcript", "")))
                elif event_type == "error":
                    logger.error("openai realtime error: %s", event)
                    if queue is not None:
                        await queue.put(("error", str(event)))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("openai realtime reader loop error")
        finally:
            # 연결이 끊겼으니 다음 세그먼트가 재연결을 시도하도록 상태를 비운다.
            self._ws = None
            self._reader_task = None

    async def _transcribe_and_publish(self, participant_identity: str, segment: SpeechSegment) -> None:
        try:
            await self._ensure_connected()
        except Exception:
            logger.exception("openai realtime connect failed participant=%s", participant_identity)
            return

        async with self._segment_lock:
            queue: asyncio.Queue = asyncio.Queue()
            self._current_segment_queue = queue
            try:
                await self._send_segment(segment)
                await self._drain_and_publish(participant_identity, segment, queue)
            except Exception:
                logger.exception("openai realtime segment failed participant=%s", participant_identity)
            finally:
                self._current_segment_queue = None

    async def _send_segment(self, segment: SpeechSegment) -> None:
        assert self._ws is not None
        resampled = resample_pcm16(segment.samples, segment.sample_rate, _REALTIME_SAMPLE_RATE)
        audio_b64 = base64.b64encode(resampled.tobytes()).decode("ascii")
        await self._ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": audio_b64}))
        await self._ws.send(json.dumps({"type": "input_audio_buffer.commit"}))

    async def _drain_and_publish(
        self, participant_identity: str, segment: SpeechSegment, queue: asyncio.Queue
    ) -> None:
        seq = self._publisher.next_seq()
        state = {"text": "", "revision": 0}

        while True:
            try:
                kind, payload = await asyncio.wait_for(queue.get(), timeout=_SEGMENT_TIMEOUT_S)
            except asyncio.TimeoutError:
                logger.warning(
                    "openai realtime segment timed out participant=%s (%dms~%dms)",
                    participant_identity, segment.start_ms, segment.end_ms,
                )
                return

            if kind == "delta":
                state["text"] += payload
                state["revision"] += 1
                self._publish(participant_identity, segment, state["text"], False, seq, state["revision"])
            elif kind == "completed":
                final_text = payload or state["text"]
                state["revision"] += 1
                self._publish(participant_identity, segment, final_text, True, seq, state["revision"])
                return
            elif kind == "error":
                logger.error("segment transcription aborted: %s", payload)
                return

    def _publish(
        self,
        participant_identity: str,
        segment: SpeechSegment,
        text: str,
        is_final: bool,
        seq: int,
        revision: int,
    ) -> None:
        text = text.strip()
        if not text:
            return
        formatted_text = split_into_lines(text)
        entry_id = self._publisher.publish(
            text=formatted_text,
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            seq=seq,
            is_final=is_final,
            revision=revision,
        )
        if is_final:
            logger.info(
                "[%s] participant=%s seq=%d (%dms~%dms)\n%s",
                entry_id, participant_identity, seq, segment.start_ms, segment.end_ms, formatted_text,
            )
