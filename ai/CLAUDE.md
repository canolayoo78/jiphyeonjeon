# CLAUDE.md (ai/)

> 정본은 [`AGENTS.md`](AGENTS.md)(이 폴더) · 루트 [`AGENTS.md`](../AGENTS.md). 이 파일은 Claude Code용
> 진행 요약 + 빠른 탐색 인덱스다. 규칙 자체는 여기 복제하지 않고 정본을 가리킨다(루트 AGENTS.md §7).


`realtime-agent`(ADR-0011) 골격을 FastAPI + raw LiveKit SDK로 만들고(ADR-0021), LiveKit 오디오 구독
<<<<<<< HEAD
→ 로컬 STT(Nemotron) → Redis Streams 발행까지 동작하는 프로토타입을 완성했다. 이어서 같은 오디오를
Nemotron/CLOVA Speech/OpenAI Realtime API 3개 엔진에 동시에 흘려 웹에서 나란히 비교하는 bake-off
구조를 얹었다(ADR-0022) — CLOVA/OpenAI API 키가 아직 없어 실제 호출 검증은 못 한 상태.
=======
→ 로컬 STT(Nemotron) → Redis Streams 발행까지 동작하는 프로토타입을 완성했다.
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331

1. **프로젝트 스캐폴딩** — `pyproject.toml`(uv), `.env.example`, `.gitignore`, `README.md`, `AGENTS.md`
2. **LiveKit 연결** (`app/livekit_client/`) — subscribe-only 토큰 자체 발급(또는 `LIVEKIT_TOKEN` 사전발급 사용), 오디오 트랙만 선택 구독, 재접속 시 이미 게시 중인 트랙도 스캔해서 놓치지 않음
3. **STT 파이프라인** (`app/stt/`) — VAD로 발화 구간을 자르고(`vad_segmenter.py`), Nemotron ASR로 스트리밍 전사(`nemotron_asr.py`), 문장부호 기준 줄바꿈 후처리 후 Redis Streams로 발행(`nemotron.py`, `redis_publisher.py`)
<<<<<<< HEAD
4. **실시간 모니터링 페이지** (`app/monitor.py`) — 브라우저에서 `GET /`로 자막을 실시간으로 확인(300ms 폴링, 문장 단위 표시, 로컬에서만 "초기화"되는 뷰), 3개 엔진을 3열로 나란히 비교
5. **헬스체크** (`app/main.py`) — `/healthz`, `/readyz`(LiveKit 연결 + 최근 프레임 수신 여부)
6. **STT 3종 bake-off** (`app/stt/fanout.py`, `clova.py`, `gpt_realtime.py`) — 같은 오디오를 Nemotron/CLOVA Speech/OpenAI Realtime API에 동시 발행, 각자 `stt:{room}:{engine}` Redis 스트림
7. **ADR** — [`docs/decisions/parkjinwoo/0021-realtime-agent-fastapi-raw-sdk.md`](../docs/decisions/parkjinwoo/0021-realtime-agent-fastapi-raw-sdk.md), [`0022-multi-engine-stt-bakeoff.md`](../docs/decisions/parkjinwoo/0022-multi-engine-stt-bakeoff.md)
=======
4. **실시간 모니터링 페이지** (`app/monitor.py`) — 브라우저에서 `GET /`로 자막을 실시간으로 확인(300ms 폴링, 문장 단위 표시, 로컬에서만 "초기화"되는 뷰)
5. **헬스체크** (`app/main.py`) — `/healthz`, `/readyz`(LiveKit 연결 + 최근 프레임 수신 여부)
6. **ADR** — [`docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md`](../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md)
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331

## 디렉토리 맵

| 경로 | 역할 |
|---|---|
| `app/main.py` | FastAPI 앱, lifespan(LiveKit 접속/해제), `/healthz`, `/readyz`, monitor 라우터 마운트 |
| `app/config.py` | `.env` 기반 설정 (`pydantic-settings`) |
| `app/monitor.py` | `GET /` 실시간 자막 모니터 페이지, `GET /api/entries` |
| `app/livekit_client/connector.py` | 룸 접속, 토큰 발급, 오디오 트랙 선택 구독 |
| `app/livekit_client/audio_stream.py` | 트랙 → 프레임 → STT로 넘기는 루프 |
| `app/stt/base.py` | `SttEngine` 프로토콜 |
| `app/stt/stub.py` | 배선 검증용 스텁(초기 버전, 지금은 `nemotron.py`가 실제 엔진) |
| `app/stt/vad_segmenter.py` | webrtcvad 기반 발화 구간 분리 (ADR-0013 VAD+overlap) |
| `app/stt/nemotron_asr.py` | `nvidia/nemotron-3.5-asr-streaming-0.6b` 래퍼 (RNNT 스트리밍 추론) |
| `app/stt/nemotron.py` | `NemotronSttEngine` — 세그먼터+ASR+문장분리+발행 조립 |
| `app/stt/redis_publisher.py` | Redis Streams 발행 (`ADR-0008` 필드명 기반, 지금은 `seq`/`revision` 자체 스키마) |

## 파이프라인 흐름

```
LiveKit(오디오 트랙) → AudioStream(프레임) → VadSegmenter(발화 구간) →
NemotronStreamingASR(부분 텍스트 스트림) → 문장부호 줄바꿈 후처리 →
Redis Streams(stt:{room}) → monitor.py(/api/entries)로 조회 가능
```

## 파라미터/튜닝 참고 문서

- [`docs/livekit-stt-api-notes.md`](docs/livekit-stt-api-notes.md) — LiveKit `AudioStream` 파라미터, `livekit-agents` 쪽 미사용 API 정리
- [`docs/local-model-tuning-points.md`](docs/local-model-tuning-points.md) — VAD 민감도, ASR 모델 옵션, 후처리, 발행 단계별 튜닝 지점과 우선순위

## 실행 방법

`README.md` 참고(`uv sync` → `.env` 채우기 → `uv run uvicorn app.main:app --port 8001`). 로컬 검증은
`infra/livekit/`의 `av-bot` 픽스처(room=`stt-test`) 사용.

## 아직 안 된 것 (열린 항목 — 완료로 보고하지 않음)

- **Redis Streams 스키마 불일치**: 지금 발행 필드(`seq`/`revision`/`text`/`start_ms`/`end_ms`)가 `CONTRACT.md` §3-3 정식 스키마(`sessionId`/`lessonId`/`segmentId` 등)와 다름 — Spring 연동 전에 맞출지 결정 필요
- **`STT_READY` 프리플라이트 미연동**: 엔드포인트(`/readyz`)만 있고 Spring `docs/frontend/api/LIVE.md` §4.2 체크리스트에서 아직 호출 안 함
- **end-to-end 미검증**: 이 세션 환경에 Docker/실제 LiveKit 서버가 없어 `av-bot` 오디오로 실제 전사까지는 확인 못함(`/healthz`·`/readyz`·설정 로딩까지만 검증됨)
- **계약 테스트 없음**: `POLICY.md` 기준 Redis Streams 메시지 스키마가 확정되면 계약 테스트 필요(지금은 스키마 자체가 확정 전이라 보류 — 근거로 남길 것)
- **파라미터 실측 튜닝 안 됨**: VAD 모드, `num_lookahead_tokens`, `AudioStream.sample_rate` 직접 요청 등 — 위 튜닝 문서에 후보만 정리된 상태
