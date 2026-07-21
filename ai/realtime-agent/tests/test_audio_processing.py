import struct

import pytest

from app.audio.normalizer import normalize_mono_pcm16
from app.audio.segmentation import VadSegmenter
from app.stt.engine import AudioChunk


def test_normalizer_preserves_mono_pcm_at_target_rate() -> None:
    pcm = struct.pack("<hhh", 100, -200, 300)

    assert normalize_mono_pcm16(AudioChunk(pcm, 16_000, 1, 20)) == pcm


def test_normalizer_downmixes_stereo_and_resamples_48k_to_16k() -> None:
    stereo = struct.pack("<" + "hh" * 960, *([1000, -1000] * 960))

    normalized = normalize_mono_pcm16(AudioChunk(stereo, 48_000, 2, 20))

    assert len(normalized) == 320 * 2
    assert set(struct.unpack("<" + "h" * 320, normalized)) == {0}


def test_normalizer_rejects_unsupported_channel_count() -> None:
    with pytest.raises(ValueError, match="unsupported channel count: 3"):
        normalize_mono_pcm16(AudioChunk(b"\0" * 6, 16_000, 3, 20))


def test_vad_closes_segment_after_minimum_speech_and_silence() -> None:
    segmenter = VadSegmenter(
        frame_ms=20,
        pad_ms=20,
        min_speech_ms=40,
        silence_close_ms=40,
    )
    decisions = iter([True, True, False, False])
    segmenter._vad = type(
        "FakeVad", (), {"is_speech": lambda _self, _frame, _rate: next(decisions)}
    )()

    segments = segmenter.push(AudioChunk(b"\0" * 320 * 2 * 4, 16_000, 1, 80))

    assert len(segments) == 1
    assert segments[0].start_ms == 0
    assert segments[0].end_ms == 80
    assert len(segments[0].pcm) == 320 * 2 * 4
