"""SttEngine 실제 구현체 — stub.py를 대체한다.

VAD로 발화 구간을 자르고 nemotron-3.5-asr-streaming-0.6b로 전사한 뒤
Redis Streams(ADR-0008 필드명)로 발행한다. realtime-agent v0 프로토타입에서
검증된 파이프라인을 그대로 옮긴 것 — 다만 이 프로젝트의 audio_stream.py는
LiveKit 쪽에 특정 sample_rate/channel을 요청하지 않으므로, 프레임을 받는
시점에 이 모듈에서 직접 16kHz mono로 변환한다.
"""
import asyncio
import logging
<<<<<<< HEAD

from livekit import rtc

from app.config import Settings
from app.stt.audio_utils import frame_to_mono16k_pcm
from app.stt.nemotron_asr import NemotronStreamingASR
from app.stt.redis_publisher import TranscriptPublisher
from app.stt.text_format import split_into_lines
=======
import re

import numpy as np
import torch
import torchaudio
from livekit import rtc

from app.config import Settings
from app.stt.nemotron_asr import NemotronStreamingASR
from app.stt.redis_publisher import TranscriptPublisher
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
from app.stt.vad_segmenter import SpeechSegment, VadSegmenter

logger = logging.getLogger(__name__)

_TARGET_SAMPLE_RATE = 16000

<<<<<<< HEAD

class NemotronSttEngine:
    ENGINE_ID = "nemotron"

=======
# 문장 끝 구두점(.!? 연속 포함, 예: "...", "?!") 뒤에서 줄바꿈.
_SENTENCE_BOUNDARY_RE = re.compile(r"[.!?]+")


def _split_into_lines(text: str) -> str:
    """완성된 문장은 한 줄로 확정하고, 아직 구두점이 안 붙은 나머지는 마지막 줄로 남긴다."""
    text = text.strip()
    if not text:
        return text

    lines: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(text):
        end = match.end()
        line = text[start:end].strip()
        if line:
            lines.append(line)
        start = end

    remainder = text[start:].strip()
    if remainder:
        lines.append(remainder)

    return "\n".join(lines)


def _frame_to_mono16k_pcm(frame: rtc.AudioFrame) -> bytes:
    samples = np.frombuffer(bytes(frame.data), dtype=np.int16)
    if frame.num_channels > 1:
        samples = samples.reshape(-1, frame.num_channels).mean(axis=1).astype(np.int16)
    if frame.sample_rate != _TARGET_SAMPLE_RATE:
        waveform = torch.from_numpy(samples.astype(np.float32) / 32768.0).unsqueeze(0)
        waveform = torchaudio.functional.resample(waveform, frame.sample_rate, _TARGET_SAMPLE_RATE)
        samples = (waveform.squeeze(0).numpy() * 32768.0).astype(np.int16)
    return samples.tobytes()


class NemotronSttEngine:
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
    def __init__(self, settings: Settings) -> None:
        self._segmenter = VadSegmenter(sample_rate=_TARGET_SAMPLE_RATE)
        self._asr = NemotronStreamingASR(settings.asr_model_id, settings.asr_language)
        self._publisher = TranscriptPublisher(
<<<<<<< HEAD
            settings.redis_url,
            f"{settings.redis_stream_key_prefix}:{settings.stt_room}:{self.ENGINE_ID}",
=======
            settings.redis_url, f"{settings.redis_stream_key_prefix}:{settings.stt_room}"
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
        )
        # generate()가 모델 인스턴스에 스트리밍 상태를 얹었다 지우는 방식이라 세그먼트
        # 두 개가 동시에 들어오면 서로 상태를 지워버린다(AttributeError) — 반드시 직렬화한다.
        self._asr_lock = asyncio.Lock()

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None:
<<<<<<< HEAD
        pcm = frame_to_mono16k_pcm(frame, _TARGET_SAMPLE_RATE)
=======
        pcm = _frame_to_mono16k_pcm(frame)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
        for segment in self._segmenter.push(pcm):
            asyncio.create_task(self._transcribe_and_publish(participant_identity, segment))

    async def _transcribe_and_publish(self, participant_identity: str, segment: SpeechSegment) -> None:
        """모델이 내놓는 텍스트 조각이 생기는 대로 바로 발행한다("단어 단위로 늘어나는"
        자막) — 같은 발화는 seq를 고정하고 revision만 올려서, 구독 쪽이 seq로 묶어
        최신 revision만 보여주면 자연스럽게 이어진다. 마지막에 is_final=True로 한 번 더
        발행해 확정 표시를 한다."""
        loop = asyncio.get_running_loop()
        seq = self._publisher.next_seq()
        state = {"text": "", "revision": 0}

        def on_chunk(chunk: str) -> None:
            state["text"] += chunk
            text = state["text"].strip()
            if not text:
                return
            state["revision"] += 1
            loop.call_soon_threadsafe(
                self._publish, participant_identity, segment, text, False, seq, state["revision"]
            )

        def drain() -> None:
            for chunk in self._asr.transcribe_stream(segment.samples, segment.sample_rate):
                on_chunk(chunk)

        async with self._asr_lock:
            await loop.run_in_executor(None, drain)

        final_text = state["text"].strip()
        if not final_text:
            return
        state["revision"] += 1
        self._publish(participant_identity, segment, final_text, True, seq, state["revision"])

    def _publish(
        self,
        participant_identity: str,
        segment: SpeechSegment,
        text: str,
        is_final: bool,
        seq: int,
        revision: int,
    ) -> None:
<<<<<<< HEAD
        formatted_text = split_into_lines(text)
=======
        formatted_text = _split_into_lines(text)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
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
