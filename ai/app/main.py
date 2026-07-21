import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.livekit_client.connector import LiveKitConnector
from app.monitor import router as monitor_router
<<<<<<< HEAD
from app.stt.clova import ClovaSttEngine
from app.stt.fanout import FanOutSttEngine
from app.stt.gpt_realtime import GptRealtimeSttEngine
=======
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
from app.stt.nemotron import NemotronSttEngine

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger(__name__)

# STT_READY 프리플라이트(docs/frontend/api/LIVE.md §4.2)가 "최근에 프레임을 받고 있는가"를
# 판단할 수 있도록 여유 시간을 둔다. 값 자체는 실제 STT 모델 붙을 때 재조정 대상.
FRAME_STALE_AFTER_SECONDS = 10.0

connector: LiveKitConnector | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global connector
    # rtc.Room()이 생성 시점의 "현재 이벤트 루프"를 붙잡아두기 때문에, uvicorn이 자기
    # 이벤트 루프를 띄우기 전인 모듈 임포트 시점에 만들면 track_subscribed 같은 이벤트가
    # 실제로 돌지 않는 루프에 예약되어 영원히 콜백이 안 온다 — 반드시 lifespan 안에서 만든다.
<<<<<<< HEAD
    # 3개 STT 엔진 성능 비교용 — 같은 오디오 프레임을 동시에 넘기고, 각자 자기 Redis
    # 스트림(stt:{room}:{engine})에 독립적으로 발행한다.
    stt_engine = FanOutSttEngine([
        NemotronSttEngine(settings),
        ClovaSttEngine(settings),
        GptRealtimeSttEngine(settings),
    ])
=======
    stt_engine = NemotronSttEngine(settings)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331
    connector = LiveKitConnector(settings, stt_engine)
    try:
        await connector.connect()
    except Exception:
        logger.exception("livekit connect failed at startup; /readyz will report not-ready")
    yield
    await connector.disconnect()


app = FastAPI(title="realtime-agent", lifespan=lifespan)
app.include_router(monitor_router)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz():
    last_frame_at = connector.last_frame_at
    frame_age = time.monotonic() - last_frame_at if last_frame_at is not None else None
    receiving_audio = frame_age is not None and frame_age < FRAME_STALE_AFTER_SECONDS
    ready = connector.connected and receiving_audio
    return {
        "ready": ready,
        "connected": connector.connected,
        "receivingAudio": receiving_audio,
        "lastFrameAgeSeconds": frame_age,
    }
