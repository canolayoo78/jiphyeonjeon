import json
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.captions import (
    CaptionContextStore,
    IngestOutcome,
    parse_caption_entry,
)


CONTRACTS_DIR = Path(__file__).parents[2] / "contracts"


def _fixture(name: str) -> dict[str, str]:
    return json.loads((CONTRACTS_DIR / "fixtures" / name).read_text(encoding="utf-8"))


def _delta(
    sequence: int,
    audio_end_ms: int,
    text: str,
    *,
    session_id: str = "session-1",
    event_id: str | None = None,
) -> dict[str, str]:
    payload = _fixture("caption-delta.valid.json")
    payload.update(
        eventId=event_id or f"event-{session_id}-{sequence}",
        sessionId=session_id,
        sttSessionId=f"stt:{session_id}",
        sequence=str(sequence),
        audioEndMs=str(audio_end_ms),
        delta=text,
    )
    return payload


def _completed(
    last_sequence: int,
    audio_end_ms: int,
    *,
    session_id: str = "session-1",
    event_id: str | None = None,
) -> dict[str, str]:
    payload = _fixture("caption-completed.valid.json")
    payload.update(
        eventId=event_id or f"completed-{session_id}-{last_sequence}",
        sessionId=session_id,
        lastSequence=str(last_sequence),
        audioEndMs=str(audio_end_ms),
    )
    return payload


def test_parser_matches_redis_string_contract_and_preserves_whitespace() -> None:
    payload = {key.encode(): value.encode() for key, value in _delta(1, 10, " 외").items()}

    entry = parse_caption_entry(payload)

    assert entry.delta == " 외"
    assert entry.sequence == "1"


@pytest.mark.parametrize(
    ("field_name", "payload_factory"),
    [
        ("sequence", lambda: _delta(1, 1, "문장")),
        ("audioEndMs", lambda: _delta(1, 1, "문장")),
        ("lastSequence", lambda: _completed(1, 1)),
        ("audioEndMs", lambda: _completed(1, 1)),
    ],
)
def test_parser_bounds_numeric_strings_to_eighteen_digits(
    field_name: str,
    payload_factory: Callable[[], dict[str, str]],
) -> None:
    accepted = payload_factory()
    accepted[field_name] = "9" * 18
    rejected = payload_factory()
    rejected[field_name] = "9" * 19

    parse_caption_entry(accepted)
    with pytest.raises(ValidationError):
        parse_caption_entry(rejected)


def test_store_safely_converts_maximum_contract_numeric_strings() -> None:
    maximum = int("9" * 18)
    store = CaptionContextStore()

    delta_outcome = store.ingest(parse_caption_entry(_delta(maximum, maximum, "최대")))
    completed_outcome = store.ingest(parse_caption_entry(_completed(maximum, maximum)))

    result = store.query("session-1", maximum)
    assert delta_outcome is IngestOutcome.APPENDED
    assert completed_outcome is IngestOutcome.COMPLETED
    assert result.items[0].sequence == maximum
    assert result.text == "최대"


@pytest.mark.parametrize(
    "mutation",
    [
        lambda payload: payload.update(sequence=1),
        lambda payload: payload.update(sequence="01"),
        lambda payload: payload.update(contractVersion="2"),
        lambda payload: payload.update(extra="not-allowed"),
        lambda payload: payload.pop("sessionId"),
    ],
)
def test_parser_rejects_values_outside_shared_schema(mutation) -> None:
    payload = _delta(1, 10, "문장")
    mutation(payload)

    with pytest.raises((ValidationError, ValueError)):
        parse_caption_entry(payload)


def test_query_is_inclusive_bounded_future_safe_and_joins_without_separator() -> None:
    store = CaptionContextStore(lookback_ms=300_000)
    for sequence, audio_end_ms, text in [
        (1, 100_000, "시작"),
        (2, 400_000, " 문장"),
        (3, 400_001, "."),
    ]:
        store.ingest(parse_caption_entry(_delta(sequence, audio_end_ms, text)))

    result = store.query("session-1", 400_000)

    assert [item.sequence for item in result.items] == [1, 2]
    assert result.text == "시작 문장"
    assert result.first_audio_end_ms == 100_000
    assert result.last_audio_end_ms == 400_000


def test_interleaved_sessions_remain_isolated() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 1_000, "A", session_id="session-a")))
    store.ingest(parse_caption_entry(_delta(1, 1_000, "B", session_id="session-b")))

    assert store.query("session-a", 1_000).text == "A"
    assert store.query("session-b", 1_000).text == "B"
    missing = store.query("session-c", 1_000)
    assert missing.available is False
    assert missing.known_session is False
    assert missing.generation_id == store.query("session-a", 1_000).generation_id


def test_duplicate_event_sequence_conflict_and_gap_do_not_duplicate_text() -> None:
    store = CaptionContextStore()
    first = parse_caption_entry(_delta(1, 1_000, "하나"))
    same_sequence = parse_caption_entry(_delta(1, 1_000, "하나", event_id="another-event"))
    conflicting_sequence = parse_caption_entry(_delta(1, 1_000, "변조", event_id="conflict-event"))

    assert store.ingest(first) is IngestOutcome.APPENDED
    assert store.ingest(first) is IngestOutcome.DUPLICATE_EVENT
    assert store.ingest(same_sequence) is IngestOutcome.DUPLICATE_SEQUENCE
    assert store.ingest(conflicting_sequence) is IngestOutcome.CONFLICT
    assert store.ingest(parse_caption_entry(_delta(3, 3_000, " 셋"))) is IngestOutcome.APPENDED

    result = store.query("session-1", 3_000)
    metrics = store.metrics_snapshot()
    assert result.text == "하나 셋"
    assert result.incomplete is True
    assert metrics["sequence_gap_total"] == 1
    assert metrics["sequence_missing_total"] == 1
    assert metrics["conflict_total"] == 1


def test_first_sequence_after_restart_marks_context_incomplete() -> None:
    store = CaptionContextStore()

    outcome = store.ingest(parse_caption_entry(_delta(3, 3_000, "재시작")))

    result = store.query("session-1", 3_000)
    assert outcome is IngestOutcome.APPENDED
    assert result.text == "재시작"
    assert result.incomplete is True
    assert store.metrics_snapshot()["sequence_missing_total"] == 2


def test_event_id_reuse_across_sessions_is_rejected() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 1_000, "A", session_id="a", event_id="same")))

    outcome = store.ingest(
        parse_caption_entry(_delta(1, 1_000, "B", session_id="b", event_id="same"))
    )

    assert outcome is IngestOutcome.CONFLICT
    assert store.query("b", 1_000).available is False


def test_completed_is_retained_and_rejects_late_delta() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 1_000, "끝")))
    completed = parse_caption_entry(_completed(1, 1_000))

    same_completion_with_new_event = parse_caption_entry(
        _completed(1, 1_000, event_id="completed-retry")
    )

    assert store.ingest(completed) is IngestOutcome.COMPLETED
    assert store.ingest(completed) is IngestOutcome.DUPLICATE_EVENT
    assert store.ingest(same_completion_with_new_event) is IngestOutcome.DUPLICATE_COMPLETION
    assert (
        store.ingest(parse_caption_entry(_delta(2, 2_000, " 늦음")))
        is IngestOutcome.AFTER_COMPLETION
    )

    result = store.query("session-1", 2_000)
    assert result.text == "끝"
    assert result.completed is True
    assert result.incomplete is True
    assert store.metrics_snapshot()["duplicate_completion_total"] == 1


def test_completion_ahead_marks_missing_tail_and_zero_is_valid() -> None:
    store = CaptionContextStore()

    assert (
        store.ingest(parse_caption_entry(_completed(0, 0, session_id="empty")))
        is IngestOutcome.COMPLETED
    )
    store.ingest(parse_caption_entry(_delta(1, 1_000, "하나")))
    store.ingest(parse_caption_entry(_completed(3, 3_000)))

    assert store.query("empty", 0).completed is True
    assert store.query("empty", 0).incomplete is False
    assert store.query("session-1", 3_000).incomplete is True
    assert store.metrics_snapshot()["sequence_missing_total"] == 2


def test_completion_behind_marks_conflict() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 1_000, "하나")))
    store.ingest(parse_caption_entry(_delta(2, 2_000, " 둘")))

    store.ingest(parse_caption_entry(_completed(1, 2_000)))

    assert store.query("session-1", 2_000).incomplete is True
    assert store.metrics_snapshot()["conflict_total"] == 1


def test_audio_time_regression_is_dropped_and_observed() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 2_000, "정상")))

    outcome = store.ingest(parse_caption_entry(_delta(2, 1_000, "역행")))
    corrected = store.ingest(
        parse_caption_entry(_delta(2, 3_000, " 교정", event_id="corrected-event"))
    )

    assert outcome is IngestOutcome.AUDIO_REGRESSION
    assert corrected is IngestOutcome.APPENDED
    assert store.query("session-1", 3_000).text == "정상 교정"
    assert store.metrics_snapshot()["audio_regression_total"] == 1


def test_audio_time_regression_is_detected_after_all_text_is_evicted() -> None:
    store = CaptionContextStore(max_bytes_per_session=1)
    store.ingest(parse_caption_entry(_delta(1, 2_000, "가")))

    outcome = store.ingest(parse_caption_entry(_delta(2, 1_000, "나")))

    result = store.query("session-1", 2_000)
    assert outcome is IngestOutcome.AUDIO_REGRESSION
    assert result.available is False
    assert result.incomplete is True
    assert store.metrics_snapshot()["audio_regression_total"] == 1


def test_completion_audio_time_regression_marks_context_incomplete() -> None:
    store = CaptionContextStore()
    store.ingest(parse_caption_entry(_delta(1, 2_000, "정상")))

    store.ingest(parse_caption_entry(_completed(1, 1_000)))

    result = store.query("session-1", 2_000)
    assert result.completed is True
    assert result.incomplete is True
    assert store.metrics_snapshot()["audio_regression_total"] == 1


def test_event_and_byte_limits_evict_oldest_context() -> None:
    event_limited = CaptionContextStore(max_events_per_session=2)
    for sequence in range(1, 4):
        event_limited.ingest(parse_caption_entry(_delta(sequence, sequence, str(sequence))))

    byte_limited = CaptionContextStore(max_bytes_per_session=4)
    byte_limited.ingest(parse_caption_entry(_delta(1, 1, "가")))
    byte_limited.ingest(parse_caption_entry(_delta(2, 2, "나")))

    event_result = event_limited.query("session-1", 3)
    assert event_result.text == "23"
    assert event_result.incomplete is True
    assert event_result.truncated is True
    assert event_limited.metrics_snapshot()["context_evictions_events_total"] == 1
    byte_result = byte_limited.query("session-1", 2)
    assert byte_result.text == "나"
    assert byte_result.incomplete is True
    assert byte_result.truncated is True
    assert byte_limited.metrics_snapshot()["context_evictions_bytes_total"] == 3
    assert byte_limited.metrics_snapshot()["context_evictions_bytes_events_total"] == 1


def test_large_delta_is_not_retained_in_dedupe_fingerprints() -> None:
    store = CaptionContextStore(max_bytes_per_session=1_024)

    store.ingest(parse_caption_entry(_delta(1, 1, "가" * 3_000)))

    metrics = store.metrics_snapshot()
    result = store.query("session-1", 1)
    assert metrics["context_bytes"] == 0
    assert metrics["context_events"] == 0
    assert metrics["truncated_sessions"] == 1
    assert metrics["event_dedupe_entries"] == 1
    assert metrics["sequence_dedupe_entries"] == 1
    assert metrics["dedupe_digest_bytes"] == 64
    assert result.known_session is True
    assert result.available is False
    assert result.incomplete is True
    assert result.truncated is True


def test_global_session_limit_is_bounded_lru() -> None:
    store = CaptionContextStore(max_sessions=2)
    store.ingest(parse_caption_entry(_delta(1, 1, "A", session_id="a")))
    store.ingest(parse_caption_entry(_delta(1, 1, "B", session_id="b")))
    store.query("a", 1)
    store.ingest(parse_caption_entry(_delta(1, 1, "C", session_id="c")))

    assert store.query("a", 1).available is True
    assert store.query("b", 1).available is False
    assert store.query("c", 1).available is True
    metrics = store.metrics_snapshot()
    assert metrics["context_evictions_sessions_total"] == 1
    assert metrics["context_evictions_session_events_total"] == 1
    assert metrics["context_evictions_session_bytes_total"] == 1
