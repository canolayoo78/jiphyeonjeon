"""CLOVA Speech 짧은 문장 인식 REST API(동기, <=60초) 연동.

Nemotron/GPT Realtime과 동일하게 이 프로젝트의 VadSegmenter로 발화를 잘라 세그먼트
단위로 처리하지만, 이 API 자체가 "오디오 전체 -> 텍스트 한 번" 동기 호출이라 중간
결과(partial)는 없다 — 세그먼트가 끝나야 확정 텍스트 한 번만 발행된다.
"""
import asyncio
import io
import logging
import wave

import numpy as np
import requests
from livekit import rtc

from app.config import Settings
from app.stt.audio_utils import frame_to_mono16k_pcm
from app.stt.redis_publisher import TranscriptPublisher
from app.stt.text_format import split_into_lines
from app.stt.vad_segmenter import SpeechSegment, VadSegmenter

logger = logging.getLogger(__name__)

_TARGET_SAMPLE_RATE = 16000
_ENDPOINT = "https://naveropenapi.apigw.ntruss.com/recog/v1/stt"
_REQUEST_TIMEOUT_S = 15


def _pcm_to_wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)  # int16
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    return buf.getvalue()


class ClovaSttEngine:
    ENGINE_ID = "clova"

    def __init__(self, settings: Settings) -> None:
        self._client_id = settings.clova_speech_client_id
        self._client_secret = settings.clova_speech_client_secret
        self._lang = settings.clova_speech_lang
        self._segmenter = VadSegmenter(sample_rate=_TARGET_SAMPLE_RATE)
        self._publisher = TranscriptPublisher(
            settings.redis_url,
            f"{settings.redis_stream_key_prefix}:{settings.stt_room}:{self.ENGINE_ID}",
        )

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None:
        pcm = frame_to_mono16k_pcm(frame, _TARGET_SAMPLE_RATE)
        for segment in self._segmenter.push(pcm):
            asyncio.create_task(self._transcribe_and_publish(participant_identity, segment))

    async def _transcribe_and_publish(self, participant_identity: str, segment: SpeechSegment) -> None:
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(None, self._recognize, segment)
        except Exception:
            logger.exception("clova stt request failed participant=%s", participant_identity)
            return

        text = text.strip()
        if not text:
            return

        seq = self._publisher.next_seq()
        formatted_text = split_into_lines(text)
        entry_id = self._publisher.publish(
            text=formatted_text,
            start_ms=segment.start_ms,
            end_ms=segment.end_ms,
            seq=seq,
            is_final=True,
            revision=1,
        )
        logger.info(
            "[%s] participant=%s seq=%d (%dms~%dms)\n%s",
            entry_id, participant_identity, seq, segment.start_ms, segment.end_ms, formatted_text,
        )

    def _recognize(self, segment: SpeechSegment) -> str:
        """동기 requests 호출 — 반드시 run_in_executor로만 부른다(이벤트 루프 블로킹 방지)."""
        wav_bytes = _pcm_to_wav_bytes(segment.samples, segment.sample_rate)
        response = requests.post(
            _ENDPOINT,
            params={"lang": self._lang},
            headers={
                "X-NCP-APIGW-API-KEY-ID": self._client_id,
                "X-NCP-APIGW-API-KEY": self._client_secret,
                "Content-Type": "application/octet-stream",
            },
            data=wav_bytes,
            timeout=_REQUEST_TIMEOUT_S,
        )
        response.raise_for_status()
        return response.json().get("text", "")
