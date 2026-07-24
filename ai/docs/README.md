# AI 서버 분리 작업 가이드

이 디렉터리는 GPU 서버 담당자와 EC2 담당자가 같은 계약을 기준으로 구현·배포·검증하기 위한
작업 문서다. 규칙의 정본은 루트 `AGENTS.md`, 공유 계약의 정본은 `docs/CONTRACT.md`, 배포 결정의
정본은 canola ADR-0015, ADR-0020, ADR-0025다. 이 문서는 정본을 복제해 바꾸는 곳이 아니라 실제 작업
순서와 완료 증거를 모으는 곳이다.

## 담당자별 시작점

| 담당 | 먼저 읽을 문서 | 소유 범위 |
|---|---|---|
| GPU 서버 | [GPU-SERVER-WORKPLAN.md](GPU-SERVER-WORKPLAN.md) | `ai/realtime-agent`, STT와 BGE-M3 inference runtime, LiveKit audio 구독, Redis 발행, lifecycle callback 송신 |
| EC2 Python | [EC2-SERVER-WORKPLAN.md](EC2-SERVER-WORKPLAN.md) | `ai-api`, `ai-worker`, contracts, RAG data·queue·cache·배포 기반 |
| Spring/미디어 연동 | [SERVER-INTEGRATION-CONTRACT.md](SERVER-INTEGRATION-CONTRACT.md) | dispatch·callback·자막 전달과 LiveKit/Egress의 공동 경계 |
| 공동 | [SERVER-INTEGRATION-CONTRACT.md](SERVER-INTEGRATION-CONTRACT.md) | metadata, callback, Redis Stream, 통합 시나리오와 완료 판정 |
| 마이그레이션 | [EC2-MIGRATION-ROADMAP.md](EC2-MIGRATION-ROADMAP.md) | 커밋별 구현 순서와 구형 `ai/app`, `ai/RAG` 제거 게이트 |

## 전체 AI 파일 구조

ADR-0015의 제품 구조는 세 서비스다. BGE-M3 GPU runtime은 내부 model-serving 인프라이고,
`ai-api`·`ai-worker` 쪽 remote adapter가 각자의 embedding port 뒤에서 이를 호출한다. 별도 도메인
서비스를 추가하는 것은 아니다.

```text
ai/
├─ realtime-agent/   # CP2: LiveKit room-bound 실시간 STT, GPU 배포
├─ bge-runtime/      # CP3: 인증 BGE-M3 CUDA inference HTTP runtime
├─ ai-api/           # CP3: 자막 context, RAG HTTP/SSE 코어와 GMS 답변 adapter
├─ ai-worker/        # CP3: RabbitMQ 기반 PPTX ingestion과 실제 인프라 E4 검증 완료
├─ contracts/        # Python↔Spring 공유 JSON Schema와 valid/invalid fixture
├─ experiments/      # 목표: 제품 import 밖 실험 코드, 현재 미구현
└─ docs/             # 담당자 작업·검증 문서
```

아래는 `realtime-agent`의 실시간 경계다. `ai-worker`와 `ai-api`는 각 서비스의 `app`을 독립 기준으로
사용하며 다른 서비스의 package를 import하지 않는다.

```text
app/main.py                 조립과 LiveKit AgentServer 등록
app/jobs/                   metadata, room job, lifecycle
app/livekit/                강사 microphone 선택과 audio source
app/audio/                  16 kHz mono 정규화와 VAD segmentation
app/stt/engine.py           provider-neutral 계약
app/stt/providers/          stub, OpenAI Realtime, Nemotron adapter
app/captions/               provider event를 caption 계약으로 변환
app/adapters/               Redis publisher·session lease·Spring callback
tests/                      위 경계의 단위·계약·job orchestration 테스트
```

의존 방향은 `entrypoint → application/pipeline → port ← adapter`다. provider가 Redis나 LiveKit를
직접 알게 만들지 않고, `main.py`에는 조립 외 업무 규칙을 넣지 않는다. 서비스끼리 다른 서비스의
`app` 패키지를 import하지 않는다.

## 문서 디렉터리 구조

```text
ai/docs/
├─ README.md                      문서의 역할과 담당자별 시작점
├─ GPU-SERVER-WORKPLAN.md         realtime-agent와 BGE runtime GPU 배포·검증
├─ EC2-SERVER-WORKPLAN.md         ai-api, ai-worker, DB·queue·cache 배포·검증
├─ SERVER-INTEGRATION-CONTRACT.md Spring, EC2, GPU 서버 사이의 공동 연동 절차
└─ EC2-MIGRATION-ROADMAP.md       구형 구조 제거와 단계별 이관 기록
```

제품 API field와 상태코드의 정본은 이 디렉터리가 아니라 `docs/CONTRACT.md`다. 서버 배치 결정의
정본은 `docs/decisions/`의 ADR이다. 이 디렉터리는 담당 작업, 실행 순서, 검증 증거와 남은 작업을
관리한다.

## 상태 표기

- **완료**: 코드와 자동 테스트가 있고 담당 환경에서 실행 증거까지 확보됨
- **부분 구현**: 코드/단위 테스트는 있으나 실제 서버 통합 증거가 없음
- **미구현**: 계약만 있고 실행 코드가 없음
- **후속**: MVP 완료 조건에서 의도적으로 제외됨

문서의 체크박스는 코드 작성만으로 체크하지 않는다. 명시된 로그, 테스트 결과, Redis entry 또는
HTTP 응답 같은 완료 증거를 남겨야 한다.

## 현재 주의사항

- 이전 `ai/app` PoC와 전용 설정·설명 문서는 M6에서 제거됐다. 과거 이관 근거는 ADR-0015에만
  남기고 신규 코드는 `ai/realtime-agent`, `ai-api`, `ai-worker` 각자의 `app`만 기준으로 판단한다.
- STT 배포와 테스트는 `ai/realtime-agent/pyproject.toml`과 그 `uv.lock`을 사용한다. BGE-M3 runtime은
  `ai/bge-runtime`의 독립 `pyproject.toml`·`uv.lock`을 사용하며, worker의 local CUDA adapter와 6GB
  GPU에 동시에 적재하지 않는다.
- secret, 참가자 token, API key는 문서·로그·Git에 기록하지 않는다.

## 개발 착수 판단

GPU 담당자는 배포 환경 구성, Nemotron H200 smoke, Redis/callback 통합을 진행한다. EC2 Python의
E2 계약, E3 저장소, E4 ingestion, E5 자막 context와 E6 로컬 BGE/GMS 조립은 구현됐다.
다음 production RAG 연결에는 BGE runtime의 GPU 서버 배포, 공유 request registry와 Spring proxy
E2E가 필요하다. Spring의 dispatch·callback 수신·FE 자막 consumer는 공동 계약의 상대 경계이며
Spring 담당 구현이다.

## 브랜치 병합 이후 우선 작업

### 1. BGE runtime을 GPU 서버로 이전

- `ai/bge-runtime` image를 GPU 서버에서 빌드하거나 registry에서 pull한다.
- 운영 GPU에서 CUDA, model revision `5617a9f`, 1024차원 unit norm을 다시 검증한다.
- model cache의 영속 volume, 사전 다운로드 또는 offline 기동 정책을 정한다.
- EC2에서만 접근 가능한 network allowlist와 token secret 주입을 구성한다.
- `ai-api`의 embedding base URL을 GPU 서버 사설 주소로 변경한다.
- timeout, 인증 실패, model mismatch, overload와 GPU process 재시작을 실제 network에서 검증한다.

### 2. ai-worker의 embedding을 원격 호출로 전환

- `ai-worker`의 embedding port용 HTTP adapter를 구현한다.
- 로컬 CUDA adapter와 remote adapter가 같은 model/revision·차원·정규화 계약을 만족하게 한다.
- EC2 worker image에서 CUDA PyTorch와 모델 cache를 제거한다.
- GPU 장애 시 새 material version을 활성화하지 않고 RabbitMQ retry/DLQ 정책으로 처리한다.
- 실제 PPTX INDEX·DELETE와 Spring terminal callback E2E를 수행한다.

### 3. GPU 공동 자원 검증

- realtime-agent STT와 bge-runtime을 동시에 실행한다.
- peak VRAM, 첫 자막 지연, 자막 누락, embedding queue 대기시간과 처리량을 기록한다.
- 허용 concurrency와 batch 크기를 측정 결과로 확정한다.
- GPU overload가 STT 실시간 처리를 방해하면 process 또는 GPU 자원을 분리한다.

### 4. EC2와 Spring 통합

- Spring이 `ai-api` 내부 SSE를 proxy하고 terminal event를 정확히 전달하는지 검증한다.
- Spring RabbitMQ producer와 worker callback 수신을 실제 서버에서 검증한다.
- LiveKit dispatch, Redis caption, RAG 질문까지 한 session 기준으로 연결한다.
- secret이 image, Git, log, callback body에 노출되지 않는지 확인한다.

### 5. 수평 확장 전 상태 외부화

- 현재 `ai-api`의 caption context와 request registry는 process memory 기반이다.
- 공유 저장소 또는 replay/checkpoint 설계 전에는 replica를 1로 유지한다.
- 여러 replica를 허용할 때 Redis consumer 분배, session affinity, requestId 멱등성을 함께 검증한다.

단, **라이브 종료 전체 통합은 즉시 구현할 수 없다.** Spring이 이미 실행 중인 room job에 “신규
오디오 수신 중단 후 flush”를 전달하는 transport와 bounded timeout 값이 아직 확정되지 않았다.
이 항목은 API/dispatch 계약을 바꾸므로 구현 전에 ADR과 `docs/CONTRACT.md`로 확정해야 한다.
그 전까지 각 담당자는 종료 command adapter를 가짜 port로 두고 orchestration 테스트까지만 작성한다.

### 저장소 정리 상태

구형 `ai/app`, `ai/RAG`, 전용 root dependency와 설명 문서는 제거됐다. 현재 제품 실행·테스트는
`ai/realtime-agent`, `bge-runtime`, `ai-api`, `ai-worker` 각각의 README와 lockfile을 기준으로 한다.
`ai/.env.example`에는 예시 키만 두고 실제 credential을 넣지 않는다. CP3 RAG는 기존 PoC를
복원하지 않고 `ai-api`와 `ai-worker`로 새로 구현한다.
