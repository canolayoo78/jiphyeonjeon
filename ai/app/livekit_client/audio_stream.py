import asyncio
import logging
from collections.abc import Callable

from livekit import rtc

from app.stt.base import SttEngine

logger = logging.getLogger(__name__)


async def stream_audio_frames(
    track: rtc.Track,
    participant_identity: str,
    stt: SttEngine,
    on_frame: Callable[[], None],
) -> None:
    """오디오 트랙에서 프레임을 뽑아 STT로 전달하는 루프. 트랙이 끝나면(구독 해제 등) 반환한다."""
    audio_stream = rtc.AudioStream(track)
    try:
        async for event in audio_stream:
            stt.feed(participant_identity, event.frame)
            on_frame()
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("audio_stream error identity=%s", participant_identity)
    finally:
        await audio_stream.aclose()
