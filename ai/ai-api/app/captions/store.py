from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass, field, fields
from enum import StrEnum
from hashlib import blake2b
from uuid import uuid4

from app.captions.models import CaptionCompleted, CaptionDelta, CaptionEntry


class IngestOutcome(StrEnum):
    APPENDED = "appended"
    COMPLETED = "completed"
    DUPLICATE_EVENT = "duplicate_event"
    DUPLICATE_SEQUENCE = "duplicate_sequence"
    DUPLICATE_COMPLETION = "duplicate_completion"
    CONFLICT = "conflict"
    AFTER_COMPLETION = "after_completion"
    AUDIO_REGRESSION = "audio_regression"


@dataclass(frozen=True, slots=True)
class CaptionContextItem:
    event_id: str
    sequence: int
    audio_end_ms: int
    text: str


@dataclass(frozen=True, slots=True)
class CaptionContextResult:
    session_id: str
    generation_id: str
    known_session: bool
    items: tuple[CaptionContextItem, ...]
    text: str
    completed: bool
    incomplete: bool
    truncated: bool
    available: bool
    first_audio_end_ms: int | None
    last_audio_end_ms: int | None


@dataclass(slots=True)
class CaptionContextMetrics:
    delta_appended_total: int = 0
    completed_total: int = 0
    duplicate_event_total: int = 0
    duplicate_sequence_total: int = 0
    duplicate_completion_total: int = 0
    conflict_total: int = 0
    after_completion_total: int = 0
    sequence_gap_total: int = 0
    sequence_missing_total: int = 0
    audio_regression_total: int = 0
    context_evictions_events_total: int = 0
    context_evictions_bytes_total: int = 0
    context_evictions_bytes_events_total: int = 0
    context_evictions_sessions_total: int = 0
    context_evictions_session_events_total: int = 0
    context_evictions_session_bytes_total: int = 0


@dataclass(slots=True)
class _SessionContext:
    items: deque[CaptionContextItem] = field(default_factory=deque)
    item_bytes: int = 0
    last_sequence: int = 0
    last_audio_end_ms: int = 0
    incomplete: bool = False
    truncated: bool = False
    completed: bool = False
    completion_fingerprint: bytes | None = None
    sequence_fingerprints: OrderedDict[int, bytes] = field(default_factory=OrderedDict)


class CaptionContextStore:
    def __init__(
        self,
        *,
        lookback_ms: int = 300_000,
        max_events_per_session: int = 1_000,
        max_bytes_per_session: int = 1_048_576,
        max_sessions: int = 1_000,
    ) -> None:
        if min(lookback_ms, max_events_per_session, max_bytes_per_session, max_sessions) <= 0:
            raise ValueError("caption context bounds must be positive")
        self._lookback_ms = lookback_ms
        self._max_events = max_events_per_session
        self._max_bytes = max_bytes_per_session
        self._max_sessions = max_sessions
        self._generation_id = uuid4().hex
        self._sessions: OrderedDict[str, _SessionContext] = OrderedDict()
        self._event_fingerprints: OrderedDict[str, bytes] = OrderedDict()
        self._event_dedupe_limit = min(max_events_per_session * max_sessions, 100_000)
        self._metrics = CaptionContextMetrics()

    def ingest(self, entry: CaptionEntry) -> IngestOutcome:
        fingerprint = _fingerprint(entry)
        existing_event = self._event_fingerprints.get(entry.eventId)
        if existing_event is not None:
            if existing_event == fingerprint:
                self._metrics.duplicate_event_total += 1
                return IngestOutcome.DUPLICATE_EVENT
            self._mark_incomplete(entry.sessionId)
            self._metrics.conflict_total += 1
            return IngestOutcome.CONFLICT

        context = self._get_or_create(entry.sessionId)
        if isinstance(entry, CaptionDelta):
            outcome = self._ingest_delta(context, entry, fingerprint)
        else:
            outcome = self._ingest_completed(context, entry, fingerprint)
        self._remember_event(entry.eventId, fingerprint)
        return outcome

    def query(
        self,
        session_id: str,
        context_time_ms: int,
        *,
        lookback_ms: int | None = None,
    ) -> CaptionContextResult:
        if context_time_ms < 0:
            raise ValueError("context_time_ms must be non-negative")
        window = self._lookback_ms if lookback_ms is None else lookback_ms
        if window <= 0:
            raise ValueError("lookback_ms must be positive")
        context = self._sessions.get(session_id)
        if context is None:
            return CaptionContextResult(
                session_id=session_id,
                generation_id=self._generation_id,
                known_session=False,
                items=(),
                text="",
                completed=False,
                incomplete=False,
                truncated=False,
                available=False,
                first_audio_end_ms=None,
                last_audio_end_ms=None,
            )
        self._sessions.move_to_end(session_id)
        lower_bound = max(0, context_time_ms - window)
        items = tuple(
            item for item in context.items if lower_bound <= item.audio_end_ms <= context_time_ms
        )
        return CaptionContextResult(
            session_id=session_id,
            generation_id=self._generation_id,
            known_session=True,
            items=items,
            text="".join(item.text for item in items),
            completed=context.completed,
            incomplete=context.incomplete,
            truncated=context.truncated,
            available=bool(items),
            first_audio_end_ms=items[0].audio_end_ms if items else None,
            last_audio_end_ms=items[-1].audio_end_ms if items else None,
        )

    def metrics_snapshot(self) -> dict[str, int]:
        event_dedupe_entries = len(self._event_fingerprints)
        sequence_dedupe_entries = sum(
            len(context.sequence_fingerprints) for context in self._sessions.values()
        )
        completion_dedupe_entries = sum(
            context.completion_fingerprint is not None for context in self._sessions.values()
        )
        snapshot = {
            metric_field.name: int(getattr(self._metrics, metric_field.name))
            for metric_field in fields(self._metrics)
        }
        snapshot.update(
            tracked_sessions=len(self._sessions),
            active_sessions=sum(not context.completed for context in self._sessions.values()),
            completed_sessions=sum(context.completed for context in self._sessions.values()),
            context_events=sum(len(context.items) for context in self._sessions.values()),
            context_bytes=sum(context.item_bytes for context in self._sessions.values()),
            event_dedupe_entries=event_dedupe_entries,
            sequence_dedupe_entries=sequence_dedupe_entries,
            completion_dedupe_entries=completion_dedupe_entries,
            dedupe_digest_bytes=(
                event_dedupe_entries + sequence_dedupe_entries + completion_dedupe_entries
            )
            * 32,
            incomplete_sessions=sum(context.incomplete for context in self._sessions.values()),
            truncated_sessions=sum(context.truncated for context in self._sessions.values()),
        )
        return snapshot

    def _ingest_delta(
        self, context: _SessionContext, entry: CaptionDelta, fingerprint: bytes
    ) -> IngestOutcome:
        sequence = int(entry.sequence)
        audio_end_ms = int(entry.audioEndMs)
        if context.completed:
            context.incomplete = True
            self._metrics.after_completion_total += 1
            return IngestOutcome.AFTER_COMPLETION

        known_sequence = context.sequence_fingerprints.get(sequence)
        if sequence <= context.last_sequence:
            if known_sequence == fingerprint:
                self._metrics.duplicate_sequence_total += 1
                return IngestOutcome.DUPLICATE_SEQUENCE
            context.incomplete = True
            self._metrics.conflict_total += 1
            return IngestOutcome.CONFLICT

        if sequence > context.last_sequence + 1:
            context.incomplete = True
            self._metrics.sequence_gap_total += 1
            self._metrics.sequence_missing_total += sequence - context.last_sequence - 1

        if context.last_sequence > 0 and audio_end_ms < context.last_audio_end_ms:
            context.incomplete = True
            self._metrics.audio_regression_total += 1
            return IngestOutcome.AUDIO_REGRESSION

        context.last_sequence = sequence
        self._remember_sequence(context, sequence, fingerprint)
        item = CaptionContextItem(
            event_id=entry.eventId,
            sequence=sequence,
            audio_end_ms=audio_end_ms,
            text=entry.delta,
        )
        context.items.append(item)
        context.item_bytes += len(entry.delta.encode("utf-8"))
        context.last_audio_end_ms = audio_end_ms
        self._metrics.delta_appended_total += 1
        self._enforce_session_bounds(context)
        return IngestOutcome.APPENDED

    def _ingest_completed(
        self, context: _SessionContext, entry: CaptionCompleted, fingerprint: bytes
    ) -> IngestOutcome:
        if context.completed:
            if context.completion_fingerprint == fingerprint:
                self._metrics.duplicate_completion_total += 1
                return IngestOutcome.DUPLICATE_COMPLETION
            context.incomplete = True
            self._metrics.conflict_total += 1
            return IngestOutcome.CONFLICT

        last_sequence = int(entry.lastSequence)
        if last_sequence > context.last_sequence:
            context.incomplete = True
            self._metrics.sequence_gap_total += 1
            self._metrics.sequence_missing_total += last_sequence - context.last_sequence
        elif last_sequence < context.last_sequence:
            context.incomplete = True
            self._metrics.conflict_total += 1
        if context.last_sequence > 0 and int(entry.audioEndMs) < context.last_audio_end_ms:
            context.incomplete = True
            self._metrics.audio_regression_total += 1
        context.completed = True
        context.completion_fingerprint = fingerprint
        self._metrics.completed_total += 1
        return IngestOutcome.COMPLETED

    def _get_or_create(self, session_id: str) -> _SessionContext:
        context = self._sessions.get(session_id)
        if context is not None:
            self._sessions.move_to_end(session_id)
            return context
        context = _SessionContext()
        self._sessions[session_id] = context
        while len(self._sessions) > self._max_sessions:
            _, evicted = self._sessions.popitem(last=False)
            self._metrics.context_evictions_sessions_total += 1
            self._metrics.context_evictions_session_events_total += len(evicted.items)
            self._metrics.context_evictions_session_bytes_total += evicted.item_bytes
        return context

    def _mark_incomplete(self, session_id: str) -> None:
        context = self._sessions.get(session_id)
        if context is not None:
            context.incomplete = True

    def _remember_event(self, event_id: str, fingerprint: bytes) -> None:
        self._event_fingerprints[event_id] = fingerprint
        self._event_fingerprints.move_to_end(event_id)
        while len(self._event_fingerprints) > self._event_dedupe_limit:
            self._event_fingerprints.popitem(last=False)

    def _remember_sequence(
        self, context: _SessionContext, sequence: int, fingerprint: bytes
    ) -> None:
        context.sequence_fingerprints[sequence] = fingerprint
        while len(context.sequence_fingerprints) > self._max_events:
            context.sequence_fingerprints.popitem(last=False)

    def _enforce_session_bounds(self, context: _SessionContext) -> None:
        while len(context.items) > self._max_events:
            self._evict_oldest(context, "events")
        while context.item_bytes > self._max_bytes and context.items:
            self._evict_oldest(context, "bytes")

    def _evict_oldest(self, context: _SessionContext, reason: str) -> None:
        item = context.items.popleft()
        item_bytes = len(item.text.encode("utf-8"))
        context.item_bytes -= item_bytes
        context.incomplete = True
        context.truncated = True
        if reason == "events":
            self._metrics.context_evictions_events_total += 1
        else:
            self._metrics.context_evictions_bytes_total += item_bytes
            self._metrics.context_evictions_bytes_events_total += 1


def _fingerprint(entry: CaptionEntry) -> bytes:
    if isinstance(entry, CaptionDelta):
        values = (
            entry.type,
            entry.sessionId,
            entry.sttSessionId,
            entry.sequence,
            entry.audioEndMs,
            entry.delta,
        )
    else:
        values = (
            entry.type,
            entry.sessionId,
            entry.lastSequence,
            entry.audioEndMs,
            entry.reason,
        )
    digest = blake2b(digest_size=32, person=b"liveclass-cap-v1")
    for value in values:
        encoded = value.encode("utf-8")
        digest.update(len(encoded).to_bytes(4, "big"))
        digest.update(encoded)
    return digest.digest()
