# GPU 서버 담당 작업·완료 설계서

## 1. 책임과 비책임

GPU 서버는 `realtime-agent`와 로컬 STT runtime을 실행하고, CP3에는 BGE-M3 inference runtime을
추가한다. Spring, LiveKit, Redis, `ai-api`, `ai-worker`는 GPU 서버에 띄우지 않는다. GPU agent는
EC2 LiveKit에 outbound 연결하고 EC2 앱 Redis와 Spring internal endpoint로 결과를 보낸다.
BGE runtime은 EC2 Python에 embedding inference만 제공하며 저장소·큐 credential을 갖지 않는다.
배치 경계의 정본은 ADR-0020과 ADR-0025다.

## 2. 서버 내부 파이프라인

### 2.1 실시간 STT

```text
LiveKit named-agent job
→ metadata 검증
→ agent:session:{sessionId} Redis lease 획득/갱신
→ room 연결 및 instructor microphone 선택
→ AudioFrame → 16 kHz mono 정규화 → VAD segmentation
→ STT_ENGINE_PROVIDER registry
   ├─ nemotron (GPU local)
   ├─ openai-realtime (외부 API 비교용)
   └─ stub (배선 테스트 전용)
→ CaptionPipeline append-only delta/stream completed 생성
→ Redis XADD 직접 await
→ Spring lifecycle callback
→ provider/audio/callback 종료 및 lease 해제
```

### 2.2 BGE-M3 embedding — 로컬 runtime 구현, GPU 서버 배포 미검증

```text
ai-worker 또는 ai-api의 authenticated bounded request
→ request size·model revision·batch 검증
→ BGE-M3 CUDA batch inference
→ 입력 순서를 보존한 1024차원 unit-norm vector 검증
→ 응답
```

PPTX 다운로드·파싱·청킹, RabbitMQ ACK/retry/DLQ, pgvector 저장과 callback은 계속 EC2가 담당한다.
인증 HTTP transport와 runtime은 `ai/bge-runtime`, 질문 client는 `ai-api`에 구현했다. 현재 증거는
로컬 RTX 4050뿐이며 GPU 서버 network/secret/deployment 검증은 후속이다.

## 3. 현재 구현 수준

| 항목 | 상태 | 근거/남은 일 |
|---|---|---|
| LiveKit Agents named worker 등록 | 부분 구현 | 코드·테스트 있음. GPU 서버에서 실제 EC2 등록 로그 필요 |
| metadata 검증 및 room 일치 검증 | 부분 구현 | `jobs/metadata.py`, `jobs/entrypoint.py`; 실제 dispatch fixture 검증 필요 |
| 강사 microphone 선택 및 audio 실패 전파 | 부분 구현 | 단위 테스트 있음. 실제 강사 재접속/track 교체 smoke 필요 |
| 교체 가능한 STT registry | 부분 구현 | stub/OpenAI/Nemotron 계약 테스트 있음 |
| Nemotron CUDA 실행 | 부분 구현 | CUDA 전용 dependency 고정. H200 load·전사·VRAM 증거 필요 |
| BGE-M3 로컬 CUDA adapter | 완료 | RTX 4050, torch 2.13.0+cu130, 17 chunks, peak allocated 2185.1 MiB smoke 통과 |
| BGE-M3 원격 inference runtime | 로컬 구현 | 인증·timeout·batch/직렬화 구현. GPU 서버 배포 증거 필요 |
| Redis caption publisher | 부분 구현 | async `XADD` 코드·fake 테스트 있음. EC2 Redis 실제 호출 필요 |
| Redis session lease | 부분 구현 | 코드·단위 테스트 있음. 두 job 경쟁 통합 테스트 필요 |
| Spring lifecycle callback 송신 | 부분 구현 | HMAC 코드·단위 테스트 있음. EC2 endpoint 왕복 필요 |
| 공통 구조화 로깅·metric | 미구현 | LiveKit log context 일부만 있음. event naming과 GPU/Redis 지표 구현 필요 |
| Spring 명시 종료 신호 수신 | 미구현/차단 | transport와 timeout 계약 확정 후 구현 |
| bounded publisher queue/drain | 후속 | MVP는 Redis `XADD` direct-await |
| callback retry/outbox | 후속 | MVP는 1회 호출 후 오류를 job 실패로 전파 |
| 다중 room 공유 모델 runtime | 후속 | ADR-0019 실험 후 채택 여부 결정 |
| 정제 자막 | 후속 | 실시간 자막과 분리, 2주차 이후 |

## 4. TODO

### 배포 준비

- [ ] `ai/.env.example`에 실제 credential이 없고 `ai/realtime-agent`가 독립 실행되는지 확인한다.
- [ ] Linux x86_64, Python 3.12, `uv`, NVIDIA driver와 `nvidia-smi`를 확인한다.
- [ ] `ai/realtime-agent/pyproject.toml`과 `uv.lock`만 기준으로 `uv sync --frozen --extra nemotron`을 실행한다.
- [ ] `LIVEKIT_*`, `STT_AGENT_NAME`, `REDIS_URL`, callback 설정을 런타임 secret으로 주입한다.
- [ ] 앱 Redis와 LiveKit 전용 Redis 주소를 혼동하지 않는다.
- [ ] `uv run ruff check app tests`와 `uv run pytest` 결과를 저장한다.

### BGE runtime 배포물 — 코드 구현, 배포 미검증

- [x] STT 프로세스와 분리된 BGE model-serving package, `pyproject.toml`, `uv.lock`을 만든다.
- [x] inference server entrypoint와 container 종료 경계를 구현한다.
- [x] `/healthz`는 프로세스 생존, `/readyz`는 CUDA·고정 revision 모델 적재 완료를 판정한다.
- [x] bearer 인증, model/revision, batch/text 제한과 순서·shape 계약을 구현한다.
- [ ] GPU 서버의 사설 endpoint, source 제한과 secret store를 구성한다.
- [ ] 배포 증거로 revision, CUDA/driver, startup time, health/readiness, peak VRAM을 남긴다.

현재 `ai-worker`는 아직 자체 local adapter를 사용한다. GPU runtime과 동시에 기동하면 6GB에서 모델이
중복 적재되므로 로컬 profile을 분리한다. EC2에서 `ai-worker` 전체를 GPU 서버로 옮기거나 local
adapter를 운영 경계로 간주하지 않는다.

위 명령은 깨끗한 Linux/CI 기준이다. Windows에서 시스템 temp ACL 오류가 있으면
`uv run pytest --basetemp=.pytest-tmp`를 사용하고 `.pytest-tmp/`는 Git에 포함하지 않는다.

### 단일 room 통합

- [ ] worker 등록 로그의 `agent_name`이 Spring 설정과 같은지 확인한다.
- [ ] Spring dispatch metadata가 파싱되고 Redis lease가 생성되는지 확인한다.
- [ ] 강사 microphone 첫 frame 뒤 `MIC_SUBSCRIBED`, `STT_RUNNING` callback을 확인한다.
- [ ] H200에서 Nemotron이 실제로 적재되고 CPU fallback 없이 추론하는지 확인한다.
- [ ] `ai:captions:live`에 delta와 completed가 계약 필드 그대로 들어가는지 확인한다.
- [ ] 정상 종료 시 `STOPPING → SUCCEEDED`, lease 해제, Redis/client close를 확인한다.

명시 종료 신호의 transport가 확정되기 전에는 room/audio source가 자연 종료되는 경로만 검증 가능하다.
Spring 요청으로 입력만 먼저 닫고 flush하는 end-to-end 완료는 체크하지 않는다.

### 실패와 격리

- [ ] 동일 `sessionId` job 두 개 중 하나만 lease를 얻고 다른 하나는 `DUPLICATE_SESSION`인지 확인한다.
- [ ] LiveKit audio task, STT provider, Redis, callback 장애가 `FAILED`로 귀결되는지 확인한다.
- [ ] agent 장애가 LiveKit 영상·채팅·녹화를 중단하지 않는지 EC2 담당자와 확인한다.
- [ ] 로그에 API key, token, callback secret, 원문 audio가 나오지 않는지 확인한다.

### BGE-M3 inference

- [x] 로컬 RTX 4050에서 실제 PPTX 전체 chunk가 CUDA로 처리되고 1024차원 unit norm인지 확인했다.
- [x] ai-api `EmbeddingPort`와 GPU runtime 사이 내부 HTTP 계약을 확정한다.
- [x] request batch/text 크기, 직렬 추론과 client timeout을 제한한다.
- [x] 요청 model revision이 적재 revision과 다르면 명시적으로 거부한다.
- [x] ai-api 요청 순서가 응답 vector 순서와 동일한지 계약 테스트한다.
- [ ] ai-worker도 같은 runtime client로 전환해 GPU 모델 중복 적재를 제거한다.
- [ ] GPU 장애 시 active material version을 유지하고 worker retry/DLQ로 수렴하는지 확인한다.
- [ ] STT와 BGE를 동시에 실행해 peak VRAM, 첫 자막 지연, embedding 처리량을 기록한다.
- [ ] BGE runtime 로그에 원문 text와 vector가 기록되지 않는지 확인한다.

## 5. 로깅 규칙

모든 job 로그는 가능하면 구조화된 필드로 다음 값을 포함한다.

```text
event, level, session_id, lesson_id, room_name, job_id,
worker_id, correlation_id, model_id, model_revision, device,
batch_size, stt_provider, duration_ms, error_code
```

- lifecycle 상태, provider start/finish, Redis publish 실패, lease 상실, cleanup 실패는 이벤트명을 고정한다.
- 자막 전문은 INFO 로그에 반복 출력하지 않는다. 디버깅 시에도 길이를 제한하고 개인정보를 고려한다.
- 예외는 terminal 경계에서 stack trace 한 번만 남기고 하위 계층에서 중복 로깅하지 않는다.
- GPU에는 model id/revision, dtype, device, batch size, allocated/reserved/peak VRAM과 첫 delta 지연을 기록한다.
- embedding 원문과 vector 값은 INFO·ERROR 로그에 남기지 않는다.

## 6. TDD와 완료 증거

변경 순서는 `실패하는 계약/단위 테스트 → 최소 구현 → 리팩터링 → 실제 통합 smoke`다.

- provider 변경: 공통 `start/push/events/finish/close`, delta 순서·공백·취소·오류 테스트
- audio 변경: track 선택, 첫 frame, listener 해제, consumer task 실패 전파 테스트
- Redis 변경: field mapping 단위 테스트 + 실제 Redis 통합 테스트
- callback 변경: raw body HMAC fixture, 상태/오류 제약, timeout/HTTP 오류 테스트
- orchestration 변경: 정상 상태 순서, lease 상실, abort/cleanup, terminal 상태 테스트
- embedding 변경: device fail-fast, batch·순서·차원·unit norm 테스트 + 실제 CUDA model smoke

완료 보고에는 commit, `ruff` 결과, pytest 개수, GPU/driver/model revision, dispatch ID, Redis entry ID,
callback 응답과 관측 로그 시각을 남긴다. 로컬 RTX 4050 smoke는 CUDA 실행 경로만 증명한다. 실제
운영 GPU의 STT+BGE 동시 실행 증거가 없으면 공유 GPU 배치는 “부분 구현”이다.
