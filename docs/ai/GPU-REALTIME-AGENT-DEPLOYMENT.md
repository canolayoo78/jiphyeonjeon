# GPU realtime-agent 배포 범위

> 결정: [canola ADR-0020](../decisions/canola/0020-stt-only-gpu-node.md) · 후속 BGE 배치:
> [ADR-0025](../decisions/canola/0025-bge-m3-gpu-inference-placement.md) · 전체 구조:
> [ARCHITECTURE.md](../ARCHITECTURE.md) · 환경변수 템플릿: [`ai/.env.example`](../../ai/.env.example)

초기 H200 서버에는 **`realtime-agent` 전체와 로컬 STT 모델만** 배포한다. Spring, LiveKit, Redis, `ai-api`, `ai-worker`는 EC2에 남긴다.

이 문서는 CP2 realtime-agent 전용 배포 절차다. CP3 BGE-M3는 추론 runtime만 별도 배포하며 현재
그 package와 기동 절차는 미구현이다. 이 문서의 realtime-agent 트리에 BGE 코드를 섞지 않는다.

## 1. GPU 서버로 가져갈 범위

필수 소스는 저장소의 다음 경계다.

```text
ai/
├─ .env.example                 # 운영 env 작성용 템플릿만
└─ realtime-agent/
   ├─ app/                      # 운영 코드 전체
   ├─ pyproject.toml            # Python/CUDA 의존성
   └─ uv.lock                   # 고정된 의존성
```

검증이나 장애 조사까지 GPU 서버에서 수행할 때만 아래를 함께 가져간다.

```text
ai/realtime-agent/tests/
ai/realtime-agent/scripts/
ai/realtime-agent/README.md
```

다음 항목은 가져가거나 배포하지 않는다.

```text
ai/realtime-agent/.venv/
ai/realtime-agent/.uv-cache/
ai/realtime-agent/.pytest_cache/
ai/realtime-agent/.ruff_cache/
ai/realtime-agent/__pycache__/
실제 .env, API secret, 기존 서버의 model cache
```

가장 안전한 방법은 저장소를 checkout한 뒤 GPU 서버에서 `ai/realtime-agent`만 실행하는 것이다. 파일만 전달한다면 위 필수 트리를 동일하게 `/opt/liveclass-ai/` 아래에 둔다. 설정 loader가 `realtime-agent`의 부모인 `/opt/liveclass-ai/.env`를 개발용 기본 위치로 보기 때문이다. 운영에서는 `.env` 파일보다 서비스 관리자 secret/environment 주입을 우선한다.

## 2. GPU 서버 런타임

- Linux x86_64
- NVIDIA H200 driver 및 `nvidia-smi` 정상 동작
- Python `3.12.x`
- `uv`
- EC2 LiveKit, 앱 Redis, Spring callback endpoint로 나가는 네트워크
- 최초 모델 다운로드가 필요하면 Hugging Face 접근 또는 사전 반입한 모델 디렉터리

현재 lock은 Nemotron용 `torch==2.13.0+cu130`을 사용한다. 설치 전에 H200 서버의 NVIDIA driver가 해당 CUDA runtime 요구사항을 만족하는지 확인한다.

## 3. 설치와 기동

```bash
cd /opt/liveclass-ai/realtime-agent
uv sync --frozen --extra nemotron --no-dev
uv run python -m app.main start
```

운영에서는 `dev`가 아니라 `start`를 사용한다. 프로세스 재시작은 systemd, Docker Compose 또는 배포 플랫폼이 담당하고 종료 시 충분한 grace period를 둔다.

## 4. GPU 서버에 주입할 설정

```dotenv
# EC2 LiveKit
LIVEKIT_URL=wss://i15a703.p.ssafy.io:7443
LIVEKIT_API_KEY=<agent 전용 key>
LIVEKIT_API_SECRET=<agent 전용 secret>
STT_AGENT_NAME=liveclass-realtime-stt

# H200 local STT
STT_ENGINE_PROVIDER=nemotron
ASR_MODEL_ID=nvidia/nemotron-3.5-asr-streaming-0.6b
ASR_LANGUAGE=ko-KR

# EC2 앱 Redis — LiveKit 전용 Redis가 아님
REDIS_URL=rediss://<app-redis-private-host>:<port>/0
CAPTION_STREAM_KEY=ai:captions:live
SESSION_LEASE_TTL_SECONDS=30

# EC2 Spring internal callback
SPRING_STATUS_CALLBACK_ENABLED=true
SPRING_STATUS_CALLBACK_URL=https://<spring-private-host>/internal/v1/ai/live-agent-status
AI_CALLBACK_SECRET=<32 bytes 이상의 공유 secret>
SPRING_STATUS_CALLBACK_TIMEOUT_SECONDS=3

LOG_LEVEL=INFO
```

`STT_AGENT_NAME`은 Spring의 dispatch 설정과 반드시 같아야 한다. 실제 secret은 Git, 이미지, 전달용 압축파일에 포함하지 않는다.

## 5. 필요한 통신

| 방향 | 대상 | 목적 |
|---|---|---|
| GPU → EC2 LiveKit | WSS 및 WebRTC/ICE | agent 등록, job 수신, 강사 microphone 구독 |
| GPU → EC2 앱 Redis | Redis TLS | session lease, caption stream 발행 |
| GPU → EC2 Spring | HTTPS | lifecycle 상태 callback |
| GPU → 모델 저장소 | HTTPS, 최초 1회 | 모델 가중치 다운로드 |

GPU 서버에 Spring·Redis·LiveKit용 public inbound API를 만들지 않는다. 연결은 VPC peering/VPN/사설망을 우선하며, EC2 보안그룹과 Redis ACL은 GPU 서버만 허용한다.

## 6. 배포 전·후 확인

테스트 도구를 포함한 검증 환경이나 CI에서는 다음을 실행한다.

```bash
cd /opt/liveclass-ai/realtime-agent
uv sync --frozen --extra nemotron
uv run ruff check app tests
uv run pytest
```

검증 후 운영 의존성만 다시 동기화하고 agent를 시작한다.

```bash
uv sync --frozen --extra nemotron --no-dev
uv run python -m app.main start
```

운영 확인 순서:

1. 시작 로그에서 `liveclass-realtime-stt` agent가 EC2 LiveKit에 등록됐는지 확인한다.
2. Spring이 테스트 room에 명시 dispatch를 생성한다.
3. GPU agent가 job을 받고 강사 microphone을 구독하는지 확인한다.
4. `nvidia-smi`로 H200 model load와 추론 사용량을 확인한다.
5. EC2 앱 Redis의 `ai:captions:live`에 `caption.delta`가 추가되는지 확인한다.
6. Spring callback과 Redis consumer를 거쳐 FE 자막까지 도달하는지 확인한다.
7. agent를 중단해도 영상·채팅·녹화가 유지되고 자막만 degraded 되는지 확인한다.

## 7. 현재 제한과 다음 수정 기준

현재 코드는 room job마다 `NemotronStreamingEngine`을 만들고 모델을 lazy load한다. 따라서 동시 room에서는 동일 모델 가중치가 중복 적재될 가능성이 있다. 초기 단일 room smoke에는 사용할 수 있지만, 다중 room 운영 전에 H200에서 VRAM·첫 자막 지연·동시 stream 품질을 측정해야 한다.

우선 수정 후보는 **GPU 프로세스 내부에서 모델 1회 적재 + room별 session state 분리**다. 이것으로 해결되지 않을 때만 agent를 EC2로 옮기고 GPU inference server와 streaming gRPC로 분리한다. 상세 실험 기준은 [공유 STT GPU runtime](references/SHARED-STT-GPU-RUNTIME.md)을 따른다.
