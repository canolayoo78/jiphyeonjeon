from typing import Protocol

from livekit import rtc


class SttEngine(Protocol):
    """LiveKit에서 구독한 오디오 프레임을 받아 STT로 넘기는 최소 계약.

    실제 모델 통합(리샘플링, 버퍼링, 부분/최종 결과 산출 등)은 이 인터페이스의
    구현체에서 다룬다 — 이 프로젝트 범위 밖(다음 작업), 별도 ADR 대상.
    """

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None: ...
