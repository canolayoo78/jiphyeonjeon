# GPU ↔ EC2 통신 계약과 통합 완료표

공유 계약의 정본은 `docs/CONTRACT.md`다. 여기서는 두 담당자가 실제 연결할 때 필요한 최소 필드와
검증 순서를 요약한다. 필드를 바꿀 때 이 파일만 수정하면 안 되며 정본과 양쪽 계약 테스트를 먼저
같이 변경한다.

## 1. 통신 지도

| 방향 | 프로토콜 | 목적 | MVP 상태 |
|---|---|---|---|
| Spring → EC2 LiveKit → GPU agent | LiveKit explicit dispatch | room job과 metadata 전달 | Python 수신 구현, Spring 송신 미구현 |
| GPU agent → EC2 앱 Redis | Redis Streams | caption delta/completed 발행 | Python 구현, Spring 소비 미구현 |
| GPU agent ↔ EC2 앱 Redis | Redis key/TTL | 중복 session lease | Python 구현, 실제 EC2 검증 전 |
| GPU agent → EC2 Spring | HTTPS callback | 준비·실행·종료·실패 상태 | Python 구현, Spring endpoint 미구현 |
| Spring → GPU agent | 미확정 | 명시적 STT 입력 종료 | 미구현; 구현 전 계약 확정 필요 |

앞의 네 경로는 현재 계약으로 즉시 개발할 수 있다. 마지막 종료 경로만 공동 결정 블로커다. 후보는
LiveKit job/room 제어 신호 또는 별도 authenticated control transport이며, 기존 callback은
GPU→Spring 단방향이므로 종료 명령에 재사용하지 않는다.

## 2. Dispatch 계약

Spring은 `room=roomName`, `agentName=liveclass-realtime-stt`로 CreateDispatch하고 metadata를 JSON
문자열로 전달한다.

```json
{
  "contractVersion": "1",
  "sessionId": "session-uuid",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "instructorIdentity": "instructor:user-42",
  "correlationId": "request-or-trace-id"
}
```

- `sessionId`: 1~128자, 첫 글자 포함 영문자·숫자 및 `._:-`만 허용
- `lessonId`: Java lesson PK를 나타내는 36자 UUID 문자열
- Spring: `sessionId + agentName`당 dispatch 하나를 원자적으로 보장
- Python: `agent:session:{sessionId}` lease를 job ID로 점유하는 2차 방어
- CreateDispatch 성공은 `STT_RUNNING`을 의미하지 않음

## 3. Lifecycle callback API

```http
POST /internal/v1/ai/live-agent-status
Content-Type: application/json
Idempotency-Key: <eventId>
X-Correlation-Id: <correlationId>
X-LiveClass-Timestamp: <epochSeconds>
X-LiveClass-Signature: v1=<hexHmacSha256>
```

서명 원문은 `timestamp + "." + raw UTF-8 body`이고 HMAC-SHA256 secret은 양 서버의
`AI_CALLBACK_SECRET`이다.

```json
{
  "eventId": "uuid",
  "eventType": "LIVE_AGENT_STATUS",
  "sessionId": "session-uuid",
  "jobId": "livekit-job-id",
  "state": "STT_RUNNING",
  "occurredAt": "2026-07-23T09:00:00Z"
}
```

`FAILED`만 `error: { code, message, retryable }`를 포함한다. 정상 순서는
`ROOM_CONNECTED → WAITING_INSTRUCTOR → MIC_SUBSCRIBED → STT_RUNNING → STOPPING → SUCCEEDED`다.
중간 실패는 달성하지 않은 상태를 생략하고 `FAILED`로 갈 수 있다.

Spring 응답은 저장 완료 `204`, 인증 실패 `401`, payload 오류 `400`, session 없음 `404`다.
timestamp 오차는 5분 이내, `eventId == Idempotency-Key`, current owner job 확인, terminal first-wins를
검증한다. MVP Python은 자동 재시도 없이 한 번 호출한다.

## 4. Redis caption 계약

Stream key는 `ai:captions:live`다. 모든 필드는 Redis string으로 전송된다.

```text
caption.delta:
eventId, type, contractVersion, sessionId, sttSessionId,
sequence, audioEndMs, delta

caption.stream.completed:
eventId, type, contractVersion, sessionId,
lastSequence, audioEndMs, reason
```

- `sequence`는 같은 session에서 1부터 단조 증가한다. `sequence`·`lastSequence`·`audioEndMs`는 signed 64-bit 교차 언어 안전성을 위해 최대 18자리 십진 문자열만 허용한다.
- `delta`는 append-only이며 선행 공백과 문장부호도 데이터다.
- Spring은 `spring-live`, 향후 Python RAG는 `ai-rag-live`라는 서로 다른 consumer group을 쓴다.
- Java가 원본 delta를 저장하며 Python은 같은 자막을 DB에 중복 저장하지 않는다.
- retention, `XAUTOCLAIM`, publisher queue는 MVP 이후 실측 과제다.

## 5. 공통 통합 시나리오

| 시나리오 | 기대 결과 | 필수 증거 |
|---|---|---|
| 정상 단일 room | 상태 순서, 연속 delta, completed, SUCCEEDED | dispatch/job/Redis entry/callback ID |
| 중복 dispatch/job | Spring 1차 차단 또는 Python `DUPLICATE_SESSION` | DB unique 결과와 lease owner |
| 강사 mic 지연 | WAITING 유지 후 첫 frame에서 실행 | callback 시각과 track identity |
| audio/provider 실패 | FAILED, 자막만 degraded | error code와 미디어 지속 증거 |
| Redis 단절 | publish 실패가 terminal 실패로 전파 | Redis 오류와 FAILED callback |
| callback 단절 | MVP job 실패, 자동 재시도 없음 | HTTP 오류와 운영 경보 |
| 정상 종료 | lastSequence 저장 후 Egress/room 종료 | completed entry와 종료 타임라인 |
| flush timeout | 누락 범위 기록 후 core 종료 계속 | timeout 로그와 ENDED 상태 |

## 6. 공동 완료 게이트

- [ ] 양 서버가 같은 `contractVersion`, `STT_AGENT_NAME`, stream key를 사용한다.
- [ ] secret을 Git에 넣지 않고 배포 환경에서 주입한다.
- [ ] GPU unit/contract tests와 EC2 contract/integration tests가 각각 통과한다.
- [ ] 실제 EC2 LiveKit + 앱 Redis + Spring + GPU Nemotron end-to-end를 한 번 이상 통과한다.
- [ ] 동일 `sessionId`로 로그를 조회해 dispatch부터 FE 마지막 delta까지 연결된다.
- [ ] 장애 시 영상·채팅·녹화가 유지되고 AI만 degraded 된다.
- [ ] 미구현/후속 항목을 TODO, disabled test 또는 빈 stub으로 완료 처리하지 않는다.
- [ ] 계약 변경이 있었다면 `docs/CONTRACT.md`, ADR, 양쪽 fixture를 함께 갱신한다.

## 7. 인수인계 결과 양식

```text
commit/deployment:
environment:
contractVersion:
sessionId / roomName / dispatchId / jobId:
GPU model revision / driver / peak VRAM:
test: ruff, pytest, Spring test 결과
evidence: callback eventId, Redis first/last entry ID, lastSequence
failure/deferred items:
owner and next action:
```
