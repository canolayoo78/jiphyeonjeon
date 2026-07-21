from __future__ import annotations

import audioop
from collections import deque
from dataclasses import dataclass

import webrtcvad

from app.stt.engine import AudioChunk


@dataclass(frozen=True, slots=True)
class SpeechSegment:
    pcm: bytes
    sample_rate: int
    start_ms: int
    end_ms: int


def normalize_mono_pcm16(chunk: AudioChunk, target_rate: int = 16_000) -> bytes:
    pcm = chunk.pcm
    if chunk.num_channels == 2:
        pcm = audioop.tomono(pcm, 2, 0.5, 0.5)
    elif chunk.num_channels != 1:
        raise ValueError(f"unsupported channel count: {chunk.num_channels}")
    if chunk.sample_rate != target_rate:
        pcm, _ = audioop.ratecv(pcm, 2, 1, chunk.sample_rate, target_rate, None)
    return pcm


class VadSegmenter:
    """Participant-local WebRTC VAD with preroll and bounded speech segments."""

    def __init__(
        self,
        sample_rate: int = 16_000,
        frame_ms: int = 20,
        pad_ms: int = 200,
        min_speech_ms: int = 300,
        max_speech_ms: int = 8_000,
        silence_close_ms: int = 500,
    ) -> None:
        self.sample_rate = sample_rate
        self._frame_ms = frame_ms
        self._frame_bytes = sample_rate * frame_ms // 1000 * 2
        self._pad_frames = max(1, pad_ms // frame_ms)
        self._min_speech_ms = min_speech_ms
        self._max_speech_ms = max_speech_ms
        self._silence_close_ms = silence_close_ms
        self._vad = webrtcvad.Vad(2)
        self._buffer = b""
        self._preroll: deque[bytes] = deque(maxlen=self._pad_frames)
        self._frames: list[bytes] = []
        self._active = False
        self._elapsed_ms = 0
        self._start_ms = 0
        self._speech_ms = 0
        self._silence_ms = 0

    def push(self, chunk: AudioChunk) -> list[SpeechSegment]:
        self._buffer += normalize_mono_pcm16(chunk, self.sample_rate)
        completed: list[SpeechSegment] = []
        while len(self._buffer) >= self._frame_bytes:
            frame, self._buffer = self._buffer[: self._frame_bytes], self._buffer[self._frame_bytes :]
            completed.extend(self._process(frame))
        return completed

    def finish(self) -> list[SpeechSegment]:
        if not self._active or self._speech_ms < self._min_speech_ms:
            return []
        return [self._flush()]

    def _process(self, frame: bytes) -> list[SpeechSegment]:
        speech = self._vad.is_speech(frame, self.sample_rate)
        self._elapsed_ms += self._frame_ms
        if not self._active:
            self._preroll.append(frame)
            if speech:
                self._active = True
                self._frames = list(self._preroll)
                self._start_ms = self._elapsed_ms - len(self._frames) * self._frame_ms
                self._speech_ms = self._frame_ms
                self._silence_ms = 0
            return []

        self._frames.append(frame)
        if speech:
            self._speech_ms += self._frame_ms
            self._silence_ms = 0
        else:
            self._silence_ms += self._frame_ms
        if self._speech_ms >= self._max_speech_ms or (
            self._speech_ms >= self._min_speech_ms
            and self._silence_ms >= self._silence_close_ms
        ):
            return [self._flush()]
        return []

    def _flush(self) -> SpeechSegment:
        segment = SpeechSegment(
            pcm=b"".join(self._frames),
            sample_rate=self.sample_rate,
            start_ms=self._start_ms,
            end_ms=self._elapsed_ms,
        )
        self._frames = []
        self._active = False
        self._speech_ms = 0
        self._silence_ms = 0
        self._preroll.clear()
        return segment
