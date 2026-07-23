# LiveKit STT 관련 파라미터/API 정리

> **주의: 이전 `ai/app` raw SDK PoC 기준 문서다.** 현재 구현은 `ai/realtime-agent`의
> `livekit-agents` AgentServer를 사용한다. 작업 기준은 [AI 서버 분리 작업 가이드](README.md)다.

이 프로젝트(`ai/`)가 실제로 쓰고 있는 것과, LiveKit이 제공하지만 아직 안 쓰는 것을 구분해서 정리한다.
설치된 `livekit` 1.1.13 패키지 소스(`.venv/Lib/site-packages/livekit/rtc/audio_stream.py`)를 직접 확인한 내용 기준.

## 1. 지금 쓰는 것: raw `livekit`(rtc) SDK

이 프로젝트는 [ADR-0021](../../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md)에 따라
`livekit-agents` 프레임워크 없이 raw SDK로 룸에 붙는다. STT/VAD 관련 API가 아니라 "오디오 프레임을
어떤 형태로 받을지"만 LiveKit이 제공한다.

### `rtc.AudioStream(track, ...)` 파라미터

`app/livekit_client/audio_stream.py`에서 지금은 `rtc.AudioStream(track)`만 호출해서 전부 기본값이다.

| 파라미터 | 기본값 | 의미 | 지금 상태 |
|---|---|---|---|
| `sample_rate` | `48000` | 이 값으로 LiveKit이 내부에서 리샘플링해서 프레임을 준다 | 미지정(48kHz로 받음) → `app/stt/nemotron.py`가 받은 뒤 16kHz로 직접 리샘플(`torchaudio.functional.resample`) |
| `num_channels` | `1` | 채널 수 | 미지정(기본 모노) |
| `frame_size_ms` | `None`(코덱 프레임 그대로, Opus면 보통 20ms) | 프레임 하나로 묶어줄 길이 — "생성 주기" | 미지정 |
| `capacity` | `0`(무제한) | 내부 프레임 큐 크기 | 미지정 |
| `noise_cancellation` | `None` | `NoiseCancellationOptions`(필터 모듈 id) 또는 커스텀 `FrameProcessor`를 꽂는 전처리 훅 | 미사용 |

**개선 가능 지점**: `AudioStream(track, sample_rate=16000, num_channels=1)`로 바로 요청하면
`nemotron.py`의 `_frame_to_mono16k_pcm()`에서 하던 수동 리샘플링(`torch`/`torchaudio` 호출)을
LiveKit 쪽으로 넘길 수 있다. 다만 지금 방식(받은 뒤 직접 변환)도 동작은 하므로 우선순위 낮은 리팩터링.

### `Track.kind` 필터링 (이미 사용 중)
`connector.py`의 `_on_track_published`/`_on_track_subscribed`에서 `rtc.TrackKind.KIND_AUDIO`만
구독하도록 필터링 — 비디오 트랙은 아예 받지 않음. 이것도 LiveKit이 제공하는 것.

## 2. LiveKit이 제공하지만 지금 안 쓰는 것: `livekit-agents` 계열

VAD, 스트리밍 STT 표준 인터페이스, 부분/최종 트랜스크립트 이벤트 같은 건 raw SDK가 아니라
별도 패키지(`livekit-agents`, `livekit-plugins-silero` 등)에 있다. `ai/pyproject.toml`에
설치돼 있지 않고, 이 프로젝트는 그 역할을 자체 구현으로 대체하고 있다.

| LiveKit 쪽 API (미사용) | 지금 이 프로젝트의 대체 구현 |
|---|---|
| `livekit.plugins.silero` VAD | `app/stt/vad_segmenter.py`의 `VadSegmenter` (`webrtcvad-wheels` 기반, `frame_ms`/`vad_mode`/`pad_ms`/`min_speech_ms`/`max_speech_ms`/`silence_close_ms` 파라미터로 세그먼트 경계 제어) |
| `livekit.agents.stt.SpeechEvent`(`START_OF_SPEECH`/`INTERIM_TRANSCRIPT`/`FINAL_TRANSCRIPT`/`END_OF_SPEECH`) | `app/stt/nemotron.py`의 `_transcribe_and_publish()` — `seq`+`revision`으로 직접 부분/최종을 표현해 Redis Streams(`is_final` 필드)로 발행 |
| `livekit.agents.stt.StreamAdapter`(배치 STT를 VAD 기준으로 스트리밍처럼 잘라줌) | `VadSegmenter` + `NemotronStreamingASR.transcribe_stream()` 조합으로 직접 구현 |

전체 워커 프레임워크(`livekit-agents`)를 도입하지 않기로 한 결정(ADR-0021)과 별개로, VAD/STT
어댑터 유틸만 라이브러리로 가져다 쓰는 것도 가능은 하다 — 지금은 `webrtcvad-wheels`로 자체
구현한 상태라 당장 바꿀 이유는 없음(필요해지면 재검토).

## 참고

- LiveKit 서버 자체에는 STT 관련 파라미터가 없다 — STT는 항상 구독자(=이 서비스) 쪽 책임이고,
  LiveKit은 "오디오 트랙을 어떤 포맷/주기로 받을지"까지만 관여한다.
- `frame_size_ms`는 아직 실측/튜닝 안 함 — VAD 세그먼터의 `frame_ms`(10/20/30ms 고정)와 별개 레이어라 혼동 주의.
