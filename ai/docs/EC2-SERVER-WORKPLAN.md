# EC2 담당 작업·완료 설계서

## 1. 책임과 비책임

EC2는 Spring 업무 권위, LiveKit/Egress, 앱 Redis와 LiveKit 전용 Redis를 운영한다. Spring이 라이브
세션·강사 권한·room 관계를 검증하고 explicit dispatch와 종료 순서를 소유한다. STT 모델 추론이나
오디오 중계는 EC2 Spring이 수행하지 않는다.

## 2. 서버 내부 파이프라인

```text
강사 라이브 시작 요청
→ Spring 권한/sessionId·lessonId·roomName 검증
→ DB에 sessionId + agentName 멱등 dispatch 상태 저장
→ EC2 LiveKit AgentDispatchService.CreateDispatch
→ GPU agent callback 수신·검증·AI 상태 저장
→ 앱 Redis spring-live consumer group으로 caption 소비
→ eventId 멱등 처리·sequence 검증·원본 delta 저장
→ FE 자막 WebSocket/SSE push

강사 종료 요청
→ session ENDING
→ STT 입력 종료 요청 및 bounded flush 대기
→ caption.stream.completed lastSequence 소비 확인
→ Egress 종료 + LiveKit DeleteRoom
→ room 부재 확인 후 ENDED
```

## 3. 현재 구현 수준

저장소 검색 기준으로 Spring의 dispatch, live-agent callback endpoint, Redis caption consumer 구현은
아직 확인되지 않았다. 따라서 아래 항목은 문서 계약만 존재하는 **미구현** 상태다. LiveKit/Egress
인프라 PoC는 별도 완료됐지만 GPU agent와의 운영 네트워크 통합은 아직 증거가 없다.

| 항목 | 상태 | 완료 기준 |
|---|---|---|
| LiveKit/Egress EC2 구성 | 부분 구현 | 기존 PoC + 운영 EC2 room/recording smoke |
| explicit named-agent dispatch | 미구현 | DB 멱등성 + LiveKit SDK 계약 테스트 + 실제 dispatch |
| lifecycle callback endpoint | 미구현 | HMAC/replay/idempotency/state transition 테스트 통과 |
| 앱 Redis caption consumer | 미구현 | 독립 group, 재시작, 중복/순서 처리 테스트 통과 |
| FE 실시간 자막 전달 | 미구현 | session 라우팅과 연결 종료 smoke |
| 종료 orchestration | 미구현 | completed/timeout 양쪽에서 core 종료 보장 |
| caption retention·XAUTOCLAIM | 후속 | MVP 실측 후 결정 |
| agent crash 자동 재기동·복구 | 후속 | 별도 운영 ADR |
| `ai-api`/`ai-worker` 배포 | 후속 | CP3에서 위치와 계약 재결정 |

## 4. TODO

dispatch, callback, caption consumer는 종료 transport 결정과 무관하므로 바로 개발한다. 종료
orchestration은 port와 fake 기반 테스트까지 진행하고 실제 adapter는 공동 계약 확정 뒤 붙인다.

### 네트워크·인프라

- [ ] 앱 Redis `6379`와 LiveKit/Egress 전용 Redis `127.0.0.1:6380`의 구성·동시 기동은 완료했다. LiveKit/Egress smoke 후 완료 처리한다.
- [ ] 앱 Redis를 공인망에 열지 않고 GPU 서버 소스만 방화벽/ACL로 허용한다.
- [ ] GPU → LiveKit WSS/WebRTC, GPU → 앱 Redis TLS, GPU → Spring HTTPS를 검증한다.
- [ ] Spring과 GPU의 `STT_AGENT_NAME`, callback secret, contract version을 배포 설정에서 맞춘다.

### Spring control plane

- [ ] `sessionId + agentName` unique/원자적 멱등성을 먼저 테스트로 고정한다.
- [ ] LiveKit CreateDispatch adapter와 metadata serializer를 구현한다.
- [ ] `POST /internal/v1/ai/live-agent-status`를 raw body 기반 HMAC 검증으로 구현한다.
- [ ] timestamp 5분, event ID 멱등성, job owner, 허용 상태 전이와 terminal first-wins를 구현한다.
- [ ] AI 실패를 라이브 미디어 상태와 분리해 자막만 degraded 처리한다.

### Redis data plane

- [ ] `spring-live` consumer group을 만들고 `ai:captions:live`를 blocking read한다.
- [ ] `eventId` 중복 제거와 `(sessionId, sequence)` 저장 제약을 구현한다.
- [ ] delta의 선행 공백·문장부호를 변경하지 않고 append-only로 저장/전달한다.
- [ ] `caption.stream.completed.lastSequence`까지 저장됐는지 확인하는 종료 조건을 구현한다.
- [ ] consumer lag, pending, 처리 실패를 로그와 metric으로 노출한다.

### 종료

- [ ] Spring이 agent 입력 종료를 전달할 실제 방식과 timeout을 확정·구현한다. 현재 계약에는 의도만 있고 전송 구현이 없다.
- [ ] flush 성공과 timeout 모두에서 Egress/room/core 종료가 계속되는 테스트를 작성한다.
- [ ] `room_finished`, `egress_ended` webhook을 완료의 유일 조건이 아닌 재조정 신호로 처리한다.

## 5. 로깅 규칙

GPU와 같은 이름을 사용한다: `session_id`, `lesson_id`, `room_name`, `job_id`, `dispatch_id`,
`correlation_id`, `event_id`, `state`, `sequence`, `redis_entry_id`, `duration_ms`, `error_code`.

- 사용자 요청부터 dispatch, callback, Redis 소비, FE push까지 `correlationId`를 유지한다.
- callback 서명값·secret, LiveKit credential/token, Redis password는 기록하지 않는다.
- 중복 callback/delta는 정상 멱등 사건으로 INFO 또는 metric 처리하고 stack trace를 남발하지 않는다.
- terminal state 충돌, sequence gap, consumer lag, flush timeout은 WARN/ERROR와 metric을 함께 남긴다.

## 6. TDD와 완료 증거

- dispatch: 동일 요청 동시 실행에도 CreateDispatch 1회인 repository/service 통합 테스트
- callback: 공식 JSON raw bytes fixture로 서명, replay, payload, 멱등, 상태 전이 계약 테스트
- Redis: 실제 Redis/Testcontainers로 group 분리, ACK, 재시작, 중복, gap, completed 테스트
- 종료: 정상 flush, agent 실패, Redis 지연, callback 유실, Egress/webhook 순서 역전 테스트
- API 계약 변경 시 `docs/CONTRACT.md`와 양쪽 fixture를 같은 커밋에서 갱신

완료 보고에는 Spring 테스트 결과, migration/constraint, dispatch ID, callback 저장 row, Redis group/entry,
FE에서 본 마지막 sequence, Egress/room 종료 시각을 남긴다.
