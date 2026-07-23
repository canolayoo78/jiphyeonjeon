# AI 서버 분리 작업 가이드

이 디렉터리는 GPU 서버 담당자와 EC2 담당자가 같은 계약을 기준으로 구현·배포·검증하기 위한
작업 문서다. 규칙의 정본은 루트 `AGENTS.md`, 공유 계약의 정본은 `docs/CONTRACT.md`, 배포 결정의
정본은 canola ADR-0015와 ADR-0020이다. 이 문서는 정본을 복제해 바꾸는 곳이 아니라 실제 작업
순서와 완료 증거를 모으는 곳이다.

## 담당자별 시작점

| 담당 | 먼저 읽을 문서 | 소유 범위 |
|---|---|---|
| GPU 서버 | [GPU-SERVER-WORKPLAN.md](GPU-SERVER-WORKPLAN.md) | `ai/realtime-agent`, GPU runtime, LiveKit audio 구독, STT, Redis 발행, lifecycle callback 송신 |
| EC2 | [EC2-SERVER-WORKPLAN.md](EC2-SERVER-WORKPLAN.md) | Spring dispatch·callback·caption consumer, LiveKit/Egress, 앱 Redis, 네트워크·secret |
| 공동 | [SERVER-INTEGRATION-CONTRACT.md](SERVER-INTEGRATION-CONTRACT.md) | metadata, callback, Redis Stream, 통합 시나리오와 완료 판정 |
| 마이그레이션 | [EC2-MIGRATION-ROADMAP.md](EC2-MIGRATION-ROADMAP.md) | 커밋별 구현 순서와 구형 `ai/app`, `ai/RAG` 제거 게이트 |

## 전체 AI 파일 구조

ADR-0015의 목표 구조는 세 배포 단위다.

```text
ai/
├─ realtime-agent/   # CP2 구현 중: LiveKit room-bound 실시간 STT, GPU 배포
├─ ai-api/           # CP3 목표: FastAPI RAG HTTP/SSE, 현재 미구현
├─ ai-worker/        # CP3 목표: RabbitMQ PPTX ingestion, 현재 미구현
├─ contracts/        # 목표: 서비스 간 schema/fixture, 현재 미구현
├─ experiments/      # 목표: 제품 import 밖 실험 코드, 현재 미구현
├─ app/              # 이전 PoC; 신규 코드가 import하면 안 됨
├─ RAG/              # 이전 PoC; CP3에서 선별 이관 전까지 제품 완료로 간주하지 않음
└─ docs/             # 담당자 작업·검증 문서
```

현재 제품 코드의 기준은 `ai/realtime-agent/app`이다.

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

## 상태 표기

- **완료**: 코드와 자동 테스트가 있고 담당 환경에서 실행 증거까지 확보됨
- **부분 구현**: 코드/단위 테스트는 있으나 실제 서버 통합 증거가 없음
- **미구현**: 계약만 있고 실행 코드가 없음
- **후속**: MVP 완료 조건에서 의도적으로 제외됨

문서의 체크박스는 코드 작성만으로 체크하지 않는다. 명시된 로그, 테스트 결과, Redis entry 또는
HTTP 응답 같은 완료 증거를 남겨야 한다.

## 현재 주의사항

- `ai/docs/stt-app-overview.md`, `livekit-stt-api-notes.md`, `local-model-tuning-points.md`는 이전
  `ai/app` PoC 경로와 raw LiveKit SDK를 설명한다. 현재 구현 판단에는 이 문서보다 본 가이드와
  `ai/realtime-agent` 코드를 우선한다.
- `ai/pyproject.toml`은 이전 PoC용이며 충돌 표식이 남아 있다. GPU 배포와 테스트는 반드시
  `ai/realtime-agent/pyproject.toml`과 그 `uv.lock`을 사용한다.
- secret, 참가자 token, API key는 문서·로그·Git에 기록하지 않는다.

## 개발 착수 판단

GPU 담당자는 배포 환경 구성, Nemotron H200 smoke, Redis/callback 통합을 바로 시작할 수 있다.
EC2 담당자도 dispatch 멱등성, callback endpoint, Redis consumer를 바로 병렬 개발할 수 있다.

단, **라이브 종료 전체 통합은 즉시 구현할 수 없다.** Spring이 이미 실행 중인 room job에 “신규
오디오 수신 중단 후 flush”를 전달하는 transport와 bounded timeout 값이 아직 확정되지 않았다.
이 항목은 API/dispatch 계약을 바꾸므로 구현 전에 ADR과 `docs/CONTRACT.md`로 확정해야 한다.
그 전까지 각 담당자는 종료 command adapter를 가짜 port로 두고 orchestration 테스트까지만 작성한다.

### 저장소 정리 상태

`ai/pyproject.toml`과 `ai/.env.example`의 merge conflict는 해소됐다. 다만 구형 `ai/app`과
`ai/CLAUDE.md`에는 충돌 표식과 raw SDK/FastAPI PoC 안내가 남아 있다. 이 경로는 제품 실행에
사용하지 않으며 [EC2 마이그레이션 로드맵](EC2-MIGRATION-ROADMAP.md)의 legacy 삭제 대상으로
관리한다.

현재 제품 실행·테스트는 `ai/realtime-agent`만 기준으로 한다. 루트 `ai/README.md`,
`ai/pyproject.toml`, `ai/uv.lock`은 legacy 제거 커밋 전까지 신규 담당자의 실행 안내나 dependency
정본으로 사용하지 않는다. `ai/.env.example`에는 예시 키만 두고 실제 credential을 넣지 않는다.
