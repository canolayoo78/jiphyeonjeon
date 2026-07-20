import logging

from livekit import rtc

logger = logging.getLogger(__name__)


class StubSttEngine:
    """실제 STT가 아니다 — 오디오 프레임이 파이프라인 끝까지 도달하는지 확인하는 배선 검증용 스텁.

    실제 로컬 STT 모델 통합은 이 클래스를 대체하는 별도 작업이다(완료로 보고하지 않음).
    """

    def __init__(self) -> None:
        self._frame_count = 0

    def feed(self, participant_identity: str, frame: rtc.AudioFrame) -> None:
        self._frame_count += 1
        if self._frame_count % 100 == 1:
            logger.info(
                "stt.stub frame#%d from=%s sample_rate=%d channels=%d samples_per_channel=%d",
                self._frame_count,
                participant_identity,
                frame.sample_rate,
                frame.num_channels,
                frame.samples_per_channel,
            )
