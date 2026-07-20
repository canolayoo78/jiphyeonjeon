"""Redis Streams 발행. ADR-0008이 명시한 필드명(start_ms/end_ms/revision)을 그대로 쓴다."""
import redis


class TranscriptPublisher:
    """seq는 발화(=VAD 세그먼트) 하나당 한 번만 발급한다 — 같은 발화를 여러 번(중간 결과
    포함) 발행할 때 revision을 올려가며 같은 seq로 계속 발행하면, 구독 쪽에서 seq로 묶어
    최신 revision만 보여주는 식으로 "단어 단위로 늘어나는" 자막을 만들 수 있다.

    seq는 프로세스 재시작에도 겹치면 안 되므로(재시작마다 1부터 다시 세면 예전 발화와
    번호가 충돌해 구독 쪽 dedup이 서로 다른 발화를 하나로 뭉개버린다) Redis에 카운터를
    둬서 스트림 수명 전체에서 유일하게 유지한다."""

    def __init__(self, redis_url: str, stream_key: str) -> None:
        self._client = redis.Redis.from_url(redis_url, decode_responses=True)
        self._stream_key = stream_key
        self._seq_key = f"{stream_key}:seq"

    def next_seq(self) -> int:
        return self._client.incr(self._seq_key)

    def publish(
        self, text: str, start_ms: int, end_ms: int, seq: int, is_final: bool = True, revision: int = 0
    ) -> str:
        fields = {
            "text": text,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "is_final": "true" if is_final else "false",
            "revision": revision,
            "seq": seq,
        }
        entry_id = self._client.xadd(self._stream_key, fields)
        return entry_id
