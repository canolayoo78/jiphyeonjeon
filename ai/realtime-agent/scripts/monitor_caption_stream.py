from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from redis.asyncio import Redis

PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from app.config import Settings, load_local_env  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay existing caption entries and keep following new Redis Stream entries."
    )
    parser.add_argument("--session-id", help="Show only one LiveClass session.")
    parser.add_argument("--from-id", default="0-0", help="Redis entry ID; default replays all.")
    parser.add_argument("--raw", action="store_true", help="Print one JSON object per entry.")
    return parser.parse_args()


def format_entry(entry_id: str, values: dict[str, str], *, raw: bool) -> str | None:
    event_type = values.get("type")
    if raw:
        return json.dumps({"redisId": entry_id, **values}, ensure_ascii=False)
    if event_type == "caption.delta":
        return values.get("delta", "")
    if event_type == "caption.stream.completed":
        return (
            "\n\n[completed "
            f"session={values.get('sessionId')} sequence={values.get('lastSequence')} "
            f"reason={values.get('reason')}]"
        )
    return None


async def monitor(
    redis: Redis,
    stream_key: str,
    *,
    session_id: str | None,
    from_id: str,
    raw: bool,
) -> None:
    cursor = from_id
    print(
        f"monitoring stream={stream_key} session={session_id or '*'} from={from_id}",
        flush=True,
    )
    while True:
        batches = await redis.xread({stream_key: cursor}, count=200, block=5_000)
        for _stream, entries in batches:
            for entry_id, values in entries:
                cursor = entry_id
                if session_id and values.get("sessionId") != session_id:
                    continue
                output = format_entry(entry_id, values, raw=raw)
                if output is not None:
                    print(output, end="\n" if raw else "", flush=True)


async def main() -> None:
    args = parse_args()
    load_local_env()
    settings = Settings.from_env()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await monitor(
            redis,
            settings.redis_stream_key,
            session_id=args.session_id,
            from_id=args.from_id,
            raw=args.raw,
        )
    finally:
        await redis.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nmonitor stopped")
