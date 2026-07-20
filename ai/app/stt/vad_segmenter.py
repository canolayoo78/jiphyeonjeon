"""VAD 기반 발화 세그먼터.

ADR-0013(통합 스트리밍 STT)의 요구사항을 그대로 구현한다:
  - 고정 시간이 아니라 VAD(무음 감지)로 잘라서 용어가 중간에 잘리는 것을 방지한다.
  - 세그먼트 시작/끝에 padding을 둬서 발화 경계의 앞뒤 음소가 잘리지 않게 한다.
  - 너무 긴 발화는 강제로 쪼개되, 쪼갤 때 overlap을 남겨 문맥이 완전히 끊기지 않게 한다.
  - "짧게"에는 하한이 있다 — min_speech_ms 미만이면 침묵이 와도 아직 닫지 않는다.
"""
from collections import deque
from dataclasses import dataclass

import numpy as np
import webrtcvad


@dataclass
class SpeechSegment:
    samples: np.ndarray  # int16 PCM, mono
    sample_rate: int
    start_ms: int  # 세그먼터가 push() 호출을 시작한 시점(t0) 기준 상대 ms
    end_ms: int


class VadSegmenter:
    def __init__(
        self,
        sample_rate: int = 16000,
        frame_ms: int = 20,
        vad_mode: int = 2,
        pad_ms: int = 200,
        min_speech_ms: int = 1000,
        max_speech_ms: int = 8000,
        silence_close_ms: int = 500,
    ):
        if frame_ms not in (10, 20, 30):
            raise ValueError("webrtcvad는 10/20/30ms 프레임만 지원한다")

        self._sample_rate = sample_rate
        self._frame_ms = frame_ms
        self._frame_bytes = int(sample_rate * frame_ms / 1000) * 2  # int16 = 2바이트
        self._pad_frames = max(1, pad_ms // frame_ms)
        self._min_speech_ms = min_speech_ms
        self._max_speech_ms = max_speech_ms
        self._silence_close_ms = silence_close_ms

        self._vad = webrtcvad.Vad(vad_mode)
        self._byte_buffer = b""
        self._preroll: deque[bytes] = deque(maxlen=self._pad_frames)

        self._elapsed_ms = 0  # push()로 들어온 오디오 누적 길이 = 세그먼터 자체 시계
        self._segment_frames: list[bytes] = []
        self._segment_active = False
        self._segment_start_ms = 0
        self._speech_ms = 0
        self._silence_ms = 0

    def push(self, pcm_bytes: bytes) -> list[SpeechSegment]:
        """새 PCM(int16 mono, self._sample_rate) 바이트를 밀어넣고, 이번 호출로 완성된
        발화 세그먼트가 있으면 반환한다(보통 0개, 가끔 1개)."""
        self._byte_buffer += pcm_bytes
        completed: list[SpeechSegment] = []

        while len(self._byte_buffer) >= self._frame_bytes:
            frame = self._byte_buffer[: self._frame_bytes]
            self._byte_buffer = self._byte_buffer[self._frame_bytes :]
            completed.extend(self._process_frame(frame))

        return completed

    def _process_frame(self, frame: bytes) -> list[SpeechSegment]:
        is_speech = self._vad.is_speech(frame, self._sample_rate)
        out: list[SpeechSegment] = []

        if not self._segment_active:
            self._preroll.append(frame)
            self._elapsed_ms += self._frame_ms
            if is_speech:
                self._segment_active = True
                self._segment_frames = list(self._preroll)
                self._segment_start_ms = self._elapsed_ms - len(self._segment_frames) * self._frame_ms
                self._speech_ms = len(self._segment_frames) * self._frame_ms
                self._silence_ms = 0
            return out

        # 세그먼트 진행 중
        self._segment_frames.append(frame)
        self._elapsed_ms += self._frame_ms
        if is_speech:
            self._silence_ms = 0
            self._speech_ms += self._frame_ms
        else:
            self._silence_ms += self._frame_ms

        should_close_on_silence = (
            self._silence_ms >= self._silence_close_ms and self._speech_ms >= self._min_speech_ms
        )
        should_force_split = self._speech_ms >= self._max_speech_ms

        if should_close_on_silence:
            out.append(self._flush_segment())
        elif should_force_split:
            out.append(self._flush_segment(keep_overlap=True))

        return out

    def _flush_segment(self, keep_overlap: bool = False) -> SpeechSegment:
        frames = self._segment_frames
        samples = np.frombuffer(b"".join(frames), dtype=np.int16)
        segment = SpeechSegment(
            samples=samples,
            sample_rate=self._sample_rate,
            start_ms=self._segment_start_ms,
            end_ms=self._segment_start_ms + len(frames) * self._frame_ms,
        )

        if keep_overlap:
            # 무음이 아니라 최대 길이 때문에 강제로 쪼갠 경우 — 마지막 pad만큼을
            # 다음 세그먼트의 시작으로 남겨서 문맥이 완전히 끊기지 않게 한다.
            overlap_frames = frames[-self._pad_frames :]
            self._segment_frames = list(overlap_frames)
            self._segment_start_ms = segment.end_ms - len(overlap_frames) * self._frame_ms
            self._speech_ms = len(overlap_frames) * self._frame_ms
            self._silence_ms = 0
            self._segment_active = True
        else:
            self._segment_frames = []
            self._segment_active = False
            self._speech_ms = 0
            self._silence_ms = 0

        return segment
