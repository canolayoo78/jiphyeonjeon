# 로컬 STT 모델(Nemotron) 파이프라인 — 바꾸거나 추가할 수 있는 지점

> **주의: 이전 `ai/app` PoC 기준 문서다.** 현재 provider/audio 구조와 GPU 작업 기준은
> [GPU 서버 담당 설계서](GPU-SERVER-WORKPLAN.md) 및 `ai/realtime-agent/app`을 우선한다.

지금 구현(`app/stt/nemotron.py` 등)을 기준으로, 어디를 건드리면 뭐가 바뀌는지 레이어별로 정리한다.
`.env`로 바로 바꿀 수 있는 것과 코드 수정이 필요한 것을 구분했다.

## 1. LiveKit에서 오디오를 받는 방식 — `app/livekit_client/audio_stream.py`

지금 `rtc.AudioStream(track)`로 전부 기본값 사용 중. 코드 수정 필요.

| 파라미터 | 지금 | 바꾸면 |
|---|---|---|
| `sample_rate`/`num_channels` | 미지정(48kHz, 1채널) | `sample_rate=16000`으로 바로 요청하면 `nemotron.py`가 수동으로 하는 리샘플링(`torchaudio.functional.resample`)을 없앨 수 있음 |
| `frame_size_ms` | 미지정(코덱 프레임 그대로) | 콜백으로 넘어오는 프레임 단위 길이 조절 |
| `noise_cancellation` | 미사용 | 전처리 필터(노이즈 캔슬링) 삽입 지점 |

## 2. 발화 구간을 자르는 방식 — `app/stt/vad_segmenter.py`

`VadSegmenter(sample_rate=_TARGET_SAMPLE_RATE)`만 호출해서 나머지는 다 기본값. 전부 하드코딩, 코드 수정 필요.

| 파라미터 | 지금 값 | 의미 |
|---|---|---|
| `vad_mode` | 2 (0~3, 클수록 민감) | 민감도 |
| `min_speech_ms` | 1000 | 세그먼트 최소 길이 — 이보다 짧으면 침묵이 와도 안 닫음 |
| `max_speech_ms` | 8000 | 세그먼트 최대 길이 — 넘으면 overlap 남기고 강제로 쪼갬 |
| `silence_close_ms` | 500 | 이만큼 침묵이 지속돼야 문장을 닫음 |
| `pad_ms` | 200 | 세그먼트 경계 앞뒤 여유(발화 시작/끝 음소 보존) |

**자막이 너무 자주/늦게 끊긴다면 여기가 1순위 튜닝 지점.**

## 3. ASR 모델 자체 — `app/stt/nemotron_asr.py`, `app/config.py`

| 항목 | 방법 | 비고 |
|---|---|---|
| 모델 교체 | `.env`의 `ASR_MODEL_ID` | 다른 HuggingFace 모델 id로 바로 교체 가능 |
| 언어 | `.env`의 `ASR_LANGUAGE` | 코드 수정 불필요 |
| `num_lookahead_tokens` | 코드(`nemotron_asr.py`) 하드코딩, 지금 6 | 스트리밍 지연 ↔ 정확도 트레이드오프 |
| 샘플링 옵션(`temperature`/`do_sample`/`num_beams`) | 코드에 아예 없음(그리디 디코딩만) | 필요하면 `generate_kwargs`에 추가 |
| 모델 종류 자체 교체(Whisper 계열 등) | `SttEngine` 프로토콜(`stt/base.py`)만 지키는 새 엔진 클래스 추가 | Nemotron과 완전히 다른 로컬 모델로 갈아끼울 때 |

## 4. 후처리/포맷 — `app/stt/nemotron.py`

- **문장 분리**: `.`/`!`/`?` 기준 줄바꿈(방금 추가). 쉼표 단위 줄바꿈, 말줄임표(`…`) 처리, 금칙어/오탈자 치환 규칙을 여기 더 넣을 수 있음(`_split_into_lines`)
- **`seq`/`revision` 구조**: 지금은 "세그먼트당 seq 1개, 텍스트 자라면서 revision만 증가"인데, 문장이 완성될 때마다 별도 seq를 발급하는 식으로 바꾸는 것도 가능

## 5. 출력/발행 — `app/stt/redis_publisher.py`, `app/config.py`

| 항목 | 방법 |
|---|---|
| Redis 연결/스트림 키 | `.env`의 `REDIS_URL`, `REDIS_STREAM_KEY_PREFIX` |
| 다른 sink 추가(로그 파일, WebSocket 등) | `nemotron.py`의 `_publish()` 한 곳만 손대면 됨 |

## 우선순위 추천

체감 효과가 큰 순서: **2번(VAD 파라미터) → 1번(AudioStream sample_rate 직접 요청) → 3번(num_lookahead_tokens)**.
