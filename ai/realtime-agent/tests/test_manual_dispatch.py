from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID

import pytest
from livekit import api

from app.livekit.manual_dispatch import (
    DispatchSafetyError,
    ManualDispatchRequest,
    create_verified_dispatch,
)


class FakeRoomService:
    def __init__(self, *, room: bool = True, microphone: bool = True) -> None:
        self.room = room
        self.microphone = microphone

    async def list_rooms(self, request):
        return SimpleNamespace(
            rooms=[SimpleNamespace(name=request.names[0])] if self.room else []
        )

    async def list_participants(self, request):
        track = SimpleNamespace(source=api.TrackSource.MICROPHONE, muted=not self.microphone)
        return SimpleNamespace(
            participants=[SimpleNamespace(identity="av-bot", tracks=[track])]
        )


class FakeDispatchService:
    def __init__(self) -> None:
        self.existing = []
        self.created = []

    async def list_dispatch(self, room_name):
        return self.existing

    async def create_dispatch(self, request):
        self.created.append(request)
        return SimpleNamespace(
            id="dispatch-1",
            room=request.room,
            agent_name=request.agent_name,
            metadata=request.metadata,
        )


def request() -> ManualDispatchRequest:
    return ManualDispatchRequest(
        room_name="stt-test",
        agent_name="liveclass-realtime-stt",
        session_id="session-1",
        lesson_id=UUID("22222222-2222-4222-8222-222222222222"),
        instructor_identity="av-bot",
        correlation_id="manual-1",
    )


async def test_creates_dispatch_only_after_room_and_microphone_verification() -> None:
    service = FakeDispatchService()
    dispatch, created = await create_verified_dispatch(FakeRoomService(), service, request())

    assert created is True
    assert dispatch.id == "dispatch-1"
    assert service.created[0].room == "stt-test"
    assert service.created[0].agent_name == "liveclass-realtime-stt"
    assert '"lessonId":"22222222-2222-4222-8222-222222222222"' in (
        service.created[0].metadata
    )


async def test_rejects_unknown_room_without_creating_dispatch() -> None:
    service = FakeDispatchService()
    with pytest.raises(DispatchSafetyError, match="room must already exist"):
        await create_verified_dispatch(FakeRoomService(room=False), service, request())
    assert service.created == []


async def test_rejects_instructor_without_live_microphone() -> None:
    service = FakeDispatchService()
    with pytest.raises(DispatchSafetyError, match="no unmuted microphone"):
        await create_verified_dispatch(
            FakeRoomService(microphone=False), service, request()
        )
    assert service.created == []


async def test_reuses_identical_dispatch() -> None:
    service = FakeDispatchService()
    existing = SimpleNamespace(
        id="dispatch-existing",
        room="stt-test",
        agent_name="liveclass-realtime-stt",
        metadata=request().metadata_json(),
    )
    service.existing = [existing]

    dispatch, created = await create_verified_dispatch(FakeRoomService(), service, request())

    assert created is False
    assert dispatch is existing
    assert service.created == []
