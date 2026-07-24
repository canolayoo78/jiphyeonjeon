from __future__ import annotations

import argparse
import asyncio
from uuid import UUID

from livekit import api

from app.config import Settings, load_local_env
from app.livekit.manual_dispatch import ManualDispatchRequest, create_verified_dispatch


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create one explicit STT dispatch only after verifying an existing room."
    )
    parser.add_argument("--room", required=True)
    parser.add_argument("--instructor", required=True)
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--lesson-id", required=True, type=UUID)
    parser.add_argument("--correlation-id", required=True)
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    load_local_env()
    settings = Settings.from_env()
    settings.validate_agent_server()
    client = api.LiveKitAPI(
        url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )
    try:
        dispatch, created = await create_verified_dispatch(
            client.room,
            client.agent_dispatch,
            ManualDispatchRequest(
                room_name=args.room,
                agent_name=settings.agent_name,
                session_id=args.session_id,
                lesson_id=args.lesson_id,
                instructor_identity=args.instructor,
                correlation_id=args.correlation_id,
            ),
        )
    finally:
        await client.aclose()
    action = "created" if created else "reused"
    print(f"dispatch {action}: id={dispatch.id} room={dispatch.room} agent={dispatch.agent_name}")


if __name__ == "__main__":
    asyncio.run(run(parse_args()))
