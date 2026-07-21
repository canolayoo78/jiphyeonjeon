# realtime-agent

LiveKit Agents named room job에서 강사 microphone만 선택 구독하고, 교체 가능한 streaming
STT engine 결과를 `ai:captions:live` 계약으로 발행한다.

## 현재 구현 범위

- LiveKit `AgentServer`와 `@server.rtc_session(agent_name=...)`
- `AutoSubscribe.SUBSCRIBE_NONE` 연결 후 강사 identity + microphone source 선택 구독
- 기존 publication scan과 신규 `track_published` 처리
- provider-neutral `StreamingSttEngine`과 registry
- append-only `caption.delta`, `caption.stream.completed` 정규화
- async Redis Stream publisher
- deterministic `stub` provider와 단위·계약·room job 테스트

실제 Nemotron provider, Redis session lease, Spring lifecycle callback은 다음 구현 단계다.
현재 기본 `stub`은 배선 검증용이며 실제 STT 완료로 간주하지 않는다.

## 검증

```powershell
uv sync
uv run pytest
uv run ruff check app tests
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

OpenAI 실행은 `uv sync`, Nemotron 실행은 `uv sync --extra nemotron`을 사용한다. Nemotron
가중치는 최초 실행 시 Hugging Face에서 내려받는다. 두 provider 모두 공통 16 kHz mono 변환과
client-side VAD를 사용하며 provider 내부에서 Redis에 직접 발행하지 않는다.
