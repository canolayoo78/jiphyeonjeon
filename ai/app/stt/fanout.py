"""여러 SttEngine에 같은 프레임을 동시에 넘기는 팬아웃 — 3개 엔진 성능 비교용."""
import logging

from livekit import rtc

from app.stt.base import SttEngine

logger = logging.getLogger(__name__)


class FanOutSttEngine:
    def __init__(self, engines: list[SttEngine]) -> None:
        self._engines = engines

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None:
        for engine in self._engines:
            try:
                engine.feed(participant_identity, frame)
            except Exception:
                logger.exception("stt engine feed failed: %s", type(engine).__name__)
