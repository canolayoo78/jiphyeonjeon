# GPU 서버 담당 작업·완료 설계서

## 1. 책임과 비책임

GPU 서버는 `realtime-agent`와 로컬 STT runtime만 실행한다. Spring, LiveKit, Redis, `ai-api`,
`ai-worker`를 GPU 서버에 띄우지 않는다. GPU agent는 EC2 LiveKit에 outbound 연결하고 EC2 앱
Redis와 Spring internal endpoint로 결과를 보낸다.

## 2. 서버 내부 파이프라인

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

## 3. 현재 구현 수준

| 항목 | 상태 | 근거/남은 일 |
|---|---|---|
| LiveKit Agents named worker 등록 | 부분 구현 | 코드·테스트 있음. GPU 서버에서 실제 EC2 등록 로그 필요 |
| metadata 검증 및 room 일치 검증 | 부분 구현 | `jobs/metadata.py`, `jobs/entrypoint.py`; 실제 dispatch fixture 검증 필요 |
| 강사 microphone 선택 및 audio 실패 전파 | 부분 구현 | 단위 테스트 있음. 실제 강사 재접속/track 교체 smoke 필요 |
| 교체 가능한 STT registry | 부분 구현 | stub/OpenAI/Nemotron 계약 테스트 있음 |
| Nemotron CUDA 실행 | 부분 구현 | CUDA 전용 dependency 고정. H200 load·전사·VRAM 증거 필요 |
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

## 5. 로깅 규칙

모든 job 로그는 가능하면 구조화된 필드로 다음 값을 포함한다.

```text
event, level, session_id, lesson_id, room_name, job_id,
worker_id, correlation_id, stt_provider, duration_ms, error_code
```

- lifecycle 상태, provider start/finish, Redis publish 실패, lease 상실, cleanup 실패는 이벤트명을 고정한다.
- 자막 전문은 INFO 로그에 반복 출력하지 않는다. 디버깅 시에도 길이를 제한하고 개인정보를 고려한다.
- 예외는 terminal 경계에서 stack trace 한 번만 남기고 하위 계층에서 중복 로깅하지 않는다.
- GPU에는 model id/revision, dtype, device, allocated/reserved/peak VRAM과 첫 delta 지연을 기록한다.

## 6. TDD와 완료 증거

변경 순서는 `실패하는 계약/단위 테스트 → 최소 구현 → 리팩터링 → 실제 통합 smoke`다.

- provider 변경: 공통 `start/push/events/finish/close`, delta 순서·공백·취소·오류 테스트
- audio 변경: track 선택, 첫 frame, listener 해제, consumer task 실패 전파 테스트
- Redis 변경: field mapping 단위 테스트 + 실제 Redis 통합 테스트
- callback 변경: raw body HMAC fixture, 상태/오류 제약, timeout/HTTP 오류 테스트
- orchestration 변경: 정상 상태 순서, lease 상실, abort/cleanup, terminal 상태 테스트

완료 보고에는 commit, `ruff` 결과, pytest 개수, GPU/driver/model revision, dispatch ID, Redis entry ID,
callback 응답과 관측 로그 시각을 남긴다. 실제 H200 증거가 없으면 “부분 구현”이다.
