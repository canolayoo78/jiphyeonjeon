import asyncio
import logging
import time

from livekit import api, rtc

from app.config import Settings
from app.livekit_client.audio_stream import stream_audio_frames
from app.stt.base import SttEngine

logger = logging.getLogger(__name__)


def _mint_subscriber_token(settings: Settings) -> str:
    """이 서비스 전용 subscribe-only 토큰을 자체 발급한다.

    브라우저용 토큰은 Spring이 발급하지만(CONTRACT.md §3-2), 이 서비스는
    서버 대 서버로 직접 붙는 별도 참가자이므로 같은 API_KEY/SECRET으로
    subscribe-only grant 토큰을 스스로 만든다(ADR-0014 grant 패턴과 동일).

    API_KEY/SECRET을 모르는 서버(예: 원격 스테이징)에 붙을 때는 LIVEKIT_TOKEN에
    사전발급 토큰을 넣어두면 그걸 그대로 쓴다.
    """
    if settings.livekit_token:
        return settings.livekit_token

    grants = api.VideoGrants(
        room_join=True,
        room=settings.stt_room,
        can_subscribe=True,
        can_publish=False,
        can_publish_data=False,
    )
    return (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(settings.agent_identity)
        .with_name(settings.agent_identity)
        .with_grants(grants)
        .to_jwt()
    )


class LiveKitConnector:
    """LiveKit 룸에 subscribe-only로 붙어 오디오 트랙만 구독하고 STT로 넘기는 커넥터."""

    def __init__(self, settings: Settings, stt: SttEngine) -> None:
        self._settings = settings
        self._stt = stt
        self._room = rtc.Room()
        self._tasks: set[asyncio.Task] = set()
        self._connected = False
        self._last_frame_at: float | None = None

        self._room.on("track_published", self._on_track_published)
        self._room.on("track_subscribed", self._on_track_subscribed)
        self._room.on("disconnected", self._on_disconnected)

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def last_frame_at(self) -> float | None:
        return self._last_frame_at

    async def connect(self) -> None:
        token = _mint_subscriber_token(self._settings)
        await self._room.connect(
            self._settings.livekit_url,
            token,
            options=rtc.RoomOptions(auto_subscribe=False),
        )
        self._connected = True
        logger.info(
            "livekit connected room=%s identity=%s target=%s",
            self._settings.stt_room,
            self._settings.agent_identity,
            self._settings.agent_target_identity or "*",
        )

        # track_published는 "새로" 게시되는 트랙에만 뜬다 — 우리보다 먼저 방에 들어와
        # 이미 게시 중인 참가자(av-bot 등)의 트랙은 이 시점에 직접 훑어야 잡힌다.
        for participant in self._room.remote_participants.values():
            for publication in participant.track_publications.values():
                self._on_track_published(publication, participant)

    async def disconnect(self) -> None:
        for task in self._tasks:
            task.cancel()
        self._tasks.clear()
        await self._room.disconnect()
        self._connected = False

    def _wants(self, participant_identity: str) -> bool:
        target = self._settings.agent_target_identity
        return not target or participant_identity == target

    def _on_track_published(
        self,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if publication.kind != rtc.TrackKind.KIND_AUDIO:
            return
        if not self._wants(participant.identity):
            return
        publication.set_subscribed(True)

    def _on_track_subscribed(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return

        def _mark_frame() -> None:
            self._last_frame_at = time.monotonic()

        task = asyncio.ensure_future(
            stream_audio_frames(track, participant.identity, self._stt, _mark_frame)
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _on_disconnected(self) -> None:
        self._connected = False
        logger.warning("livekit disconnected room=%s", self._settings.stt_room)
