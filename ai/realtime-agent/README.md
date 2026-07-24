# realtime-agent

LiveKit Agents named room job에서 강사 microphone만 선택 구독하고, 교체 가능한 streaming
STT engine 결과를 `ai:captions:live` 계약으로 발행한다.

## 디렉터리 구조

```text
realtime-agent/
├─ app/
│  ├─ main.py          LiveKit AgentServer 등록과 adapter 조립
│  ├─ config.py        LiveKit, Redis, STT, callback 환경변수 검증
│  ├─ jobs/
│  │  ├─ entrypoint.py room job orchestration과 자원 정리
│  │  ├─ metadata.py   Spring dispatch metadata 파싱
│  │  └─ lifecycle.py  상태와 공개 오류 분류
│  ├─ livekit/
│  │  ├─ audio_source.py 강사 microphone 선택·구독·audio chunk 공급
│  │  ├─ subscription.py publication 선택 규칙
│  │  └─ manual_dispatch.py 로컬 기존 room dispatch 보조
│  ├─ audio/
│  │  ├─ normalizer.py 16 kHz mono PCM 변환
│  │  └─ segmentation.py client-side VAD 구간 생성
│  ├─ stt/
│  │  ├─ engine.py     provider-neutral streaming STT port
│  │  ├─ registry.py   설정 이름으로 provider 생성
│  │  └─ providers/    stub, OpenAI Realtime, Nemotron 구현
│  ├─ captions/
│  │  ├─ models.py     caption delta/completed 모델
│  │  └─ pipeline.py   STT event를 caption event로 변환
│  └─ adapters/
│     ├─ redis_caption_publisher.py Redis Stream publisher
│     ├─ redis_session_lease.py     session 중복 job 방지
│     └─ spring_status_callback.py  서명된 lifecycle callback
├─ scripts/            room 조회, 수동 dispatch, 자막 monitor
├─ tests/              audio·provider·계약·room job 테스트
├─ pyproject.toml
├─ uv.lock
└─ README.md
```

## 통신과 데이터 소유권

| 대상 | 방식 | 방향 | 목적 |
|---|---|---|---|
| Spring | LiveKit explicit dispatch | Spring → agent | room, session, lesson, 강사 identity 전달 |
| LiveKit | Agents job + WebRTC audio track | LiveKit → agent | 할당된 room 연결과 강사 microphone 수신 |
| Redis | lease key | agent ↔ Redis | 같은 session의 중복 STT job 차단 |
| Redis | Stream `ai:captions:live` | agent → Redis | `caption.delta`, `caption.stream.completed` 발행 |
| Spring | 서명된 내부 HTTP callback | agent → Spring | room/STT lifecycle 및 terminal 실패 보고 |
| STT provider | local CUDA 또는 provider API | agent ↔ provider | audio를 streaming text event로 변환 |

agent는 PostgreSQL과 MinIO를 사용하지 않는다. 영속 상태를 소유하지 않으며 Redis에는 lease와 append-only
caption event만 기록한다. room 생성, dispatch 권한, session 상태의 정본은 Spring이 소유한다.

Spring lifecycle callback은 `X-LiveClass-Timestamp`와
`X-LiveClass-Signature: v1=<HMAC-SHA256>`로 서명하며 `Idempotency-Key`와
`X-Correlation-Id`를 포함한다. Spring은 callback의 timestamp, signature와 event id 멱등성을
검증해야 한다.

운영 H200 서버로 가져갈 파일, 환경변수와 기동 절차는
[GPU realtime-agent 배포 범위](../../docs/ai/GPU-REALTIME-AGENT-DEPLOYMENT.md)를 따른다.

## 현재 구현 범위

- LiveKit `AgentServer`와 `@server.rtc_session(agent_name=...)`
- `AutoSubscribe.SUBSCRIBE_NONE` 연결 후 강사 identity + microphone source 선택 구독
- 기존 publication scan과 신규 `track_published` 처리
- provider-neutral `StreamingSttEngine`과 registry
- append-only `caption.delta`, `caption.stream.completed` 정규화
- async Redis Stream publisher
- Redis session lease와 서명된 Spring lifecycle callback 송신
- `stub`, OpenAI Realtime, NVIDIA Nemotron provider와 단위·계약·room job 테스트

lease와 callback은 코드·단위 테스트까지 구현됐지만 실제 EC2 Redis/Spring 왕복 검증 전이므로
운영 완료로 간주하지 않는다. `stub`도 배선 검증용이며 실제 STT 완료로 간주하지 않는다.

## 검증

```powershell
uv sync --frozen
uv run pytest
uv run ruff check app tests
```

Windows에서 시스템 pytest temp ACL이 잠긴 개발 환경은 workspace 안의 ignored basetemp를 명시한다.

```powershell
uv run pytest --basetemp=.pytest-tmp
```

## 로컬 agent server

서버 시작 시 환경변수를 다음 우선순위로 자동 로드한다.

1. 이미 주입된 프로세스/container 환경변수
2. AI 로컬 설정 SSOT인 `ai/.env`
3. 코드 기본값

모든 AI 서비스의 로컬 설정은 `ai/.env` 한 곳에서 관리한다. `.env`는 Git에서 제외되고
`ai/.env.example`만 공유한다.

```powershell
Copy-Item ../.env.example ../.env
uv run python -m app.main dev
```

`ai/.env`에 값이 있으면 별도 PowerShell `$env:...` 설정 없이 자동 주입된다. 운영에서는
파일을 복사하지 않고 container/Kubernetes secret 환경변수로 주입한다. LiveKit 내부
Redis가 아니라 루트
`docker-compose.yml`의 앱 Redis 주소를 `REDIS_URL`에 지정한다.

Spring은 같은 `STT_AGENT_NAME`으로 explicit dispatch하고 ADR-0011 metadata를 전달해야 한다.

## 기존 LiveKit 방 조회

`ai/.env`의 `LIVEKIT_URL`과 기발급 참가자 `LIVEKIT_TOKEN`으로 기존 방에 읽기 전용으로
접속하여 방 이름, 참가자 identity, microphone publication을 확인할 수 있다. 토큰 원문은
출력하지 않으며 조회 후 즉시 연결을 종료한다.

```powershell
uv run python scripts/probe_livekit_room.py
```

이 토큰은 방 조회용이며 agent dispatch 생성 권한을 대신하지 않는다.

조회 결과의 room과 unmuted microphone participant identity를 사용해 기존 방에만 수동
dispatch를 생성할 수 있다. 이 명령은 방과 microphone을 먼저 검증하므로 room 오타로 새 방을
생성하지 않는다. 동일 metadata의 dispatch가 있으면 새로 만들지 않고 재사용한다.

```powershell
uv run python scripts/dispatch_existing_room.py `
  --room stt-test `
  --instructor av-bot `
  --session-id manual-stt-1 `
  --lesson-id 22222222-2222-4222-8222-222222222222 `
  --correlation-id manual-stt-1
```

수동 dispatch는 로컬 검증 전용이다. 운영 시작 권위와 멱등성은 Spring이 소유한다.

## 실시간 자막 Stream 모니터링

기존 entry를 처음부터 재생하고 이후 entry를 계속 따라간다. 기본 출력은 `delta`를 그대로 이어 붙인
누적 자막이며 `Ctrl+C`로 종료한다.

```powershell
uv run python scripts/monitor_caption_stream.py --session-id manual-stt-1
```

Redis field 전체를 JSON Lines로 보려면 `--raw`를 사용한다.

```powershell
uv run python scripts/monitor_caption_stream.py --session-id manual-stt-1 --raw
```

`--from-id 0-0`은 전체 재생(기본값), `--from-id $`는 실행 이후 신규 entry만 표시한다.

## STT provider 전환

`ai/.env`의 `STT_ENGINE_PROVIDER`만 바꿔 동일한 LiveKit/Redis 경로에서 실행한다.

```dotenv
STT_ENGINE_PROVIDER=openai-realtime
OPENAI_API_KEY=sk-...
OPENAI_REALTIME_TRANSCRIPTION_MODEL=gpt-realtime-whisper
OPENAI_REALTIME_TRANSCRIPTION_DELAY=low

# 또는 로컬 Nemotron
STT_ENGINE_PROVIDER=nemotron
ASR_MODEL_ID=nvidia/nemotron-3.5-asr-streaming-0.6b
ASR_LANGUAGE=ko-KR
```

OpenAI 실행은 `uv sync --frozen`, Nemotron 실행은 `uv sync --frozen --extra nemotron`을 사용한다. Nemotron
가중치는 최초 실행 시 Hugging Face에서 내려받는다. 현재 Nemotron extra는 검증된
PyTorch `2.13.0+cu130`을 사용하며 NVIDIA GPU가 있는 Windows/Linux runtime 전용이다.
CPU와 macOS 실행은 지원하지 않는다. 두 provider 모두 공통 16 kHz mono 변환과 client-side
VAD를 사용하며 provider 내부에서 Redis에 직접 발행하지 않는다.
