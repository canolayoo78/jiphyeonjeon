# Java Backend ↔ Python AI 연동 명세

> 상위 계약: [CONTRACT.md](../CONTRACT.md) · 아키텍처: [ARCHITECTURE.md](../ARCHITECTURE.md) · [Python AI 기능 문서](README.md)
>
> **상태:** `CONTRACT.md`에 반영된 material, Q&A, 자막, 라이브 agent 경계는 확정이다.
> 이 문서에서 명시적으로 후속 후보라 표시한 progress, ROI, 정제 자막만 draft다.

Python 내부 구현은 제외하고 Java Backend와 Python AI 사이의 최소 입출력만 정의한다.

## 1. 연동 목록

| 기능 | 방향 | 방식 |
|---|---|---|
| PPTX 등록·삭제 | Java → AI | RabbitMQ |
| PPTX 처리 상태·결과 | AI → Java | MVP 서명 HTTP callback, RabbitMQ result는 후속 |
| 챗봇 질문·답변 | Java → AI → Java | HTTP + SSE |
| 실시간 자막 delta | AI → Java | Redis Stream → Java SSE |
| Markdown 정제 자막 | AI → Java | 2주차 재검토로 보류 |
| 라이브 agent 시작 | Java → LiveKit → AI | LiveKit explicit dispatch |

## 2. 공통 규칙

- JSON 필드는 `camelCase`다.
- Java 도메인 PK인 `courseId`, `lessonId`, `materialId`는 UUID 문자열로 전달한다. AI DB도 이 세 값은 PostgreSQL native `uuid`로 저장한다.
- 강의 시간은 세션 시작을 `0`으로 하는 상대 밀리초다.
- 파일과 이미지는 Base64가 아닌 MinIO의 `bucket + objectKey`로 전달한다.
- 사용자 인증·수강 권한·호출 제한은 Java가 먼저 검증한다.

## 3. Java → AI

### 3-1. PPTX 등록 이벤트

강사 자료가 MinIO에 완전히 저장된 후 RabbitMQ로 발행한다.

- exchange: `ai.material.jobs` (durable direct)
- routing key: `material.job`
- message: `contentType=application/json`, `deliveryMode=persistent`
- Spring은 publisher confirm을 받은 뒤에만 outbox 발행 완료로 기록한다.
- queue/retry/DLQ는 AI worker 운영 경계이며 Spring이 직접 발행하거나 소비하지 않는다.

```json
{
  "contractVersion": "1",
  "jobId": "job-uuid",
  "idempotencyKey": "material-123-v1-index",
  "taskType": "MATERIAL_INDEX",
  "tenantId": "tenant-1",
  "courseId": "11111111-1111-4111-8111-111111111111",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "materialVersion": 1,
  "inputRef": {
    "bucket": "lecture-materials",
    "objectKey": "lessons/22222222-2222-4222-8222-222222222222/materials/33333333-3333-4333-8333-333333333333/v1.pptx"
  },
  "correlationId": "correlation-uuid"
}
```

| Key | 의미 |
|---|---|
| `jobId` | 작업 고유 ID. 중복 처리 방지와 진행 상태 연결에 사용 |
| `taskType` | 등록·재등록은 항상 `MATERIAL_INDEX` |
| `lessonId` | 자료가 속한 강의 ID. RAG 검색 범위로 사용 |
| `materialId` | Java가 발급한 자료 ID. 재등록·삭제 기준 |
| `inputRef` | PPTX가 저장된 MinIO `bucket + objectKey`. key는 `materialVersion`별로 불변이며 새 버전이 기존 객체를 덮어쓰면 안 됨 |
| `materialVersion` | 같은 자료의 늦은 작업이 최신 상태를 덮지 못하게 하는 단조 증가 버전 |

- AI는 `jobId` 중복을 무시한다.
- 같은 `materialId`가 다시 등록되면 기존 임베딩을 교체한다.
- 파일이나 만료되는 presigned URL은 메시지에 넣지 않는다.

### 3-2. PPTX 삭제 이벤트

Spring이 자료를 삭제 예정 상태로 전환한 뒤 RabbitMQ로 발행한다. 원본 객체를 먼저 삭제하지 않는다.

```json
{
  "contractVersion": "1",
  "jobId": "job-uuid",
  "idempotencyKey": "material-123-v2-delete",
  "taskType": "MATERIAL_DELETE",
  "tenantId": "tenant-1",
  "courseId": "11111111-1111-4111-8111-111111111111",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "materialVersion": 2,
  "inputRef": {
    "bucket": "lecture-materials",
    "objectKey": "lessons/22222222-2222-4222-8222-222222222222/materials/33333333-3333-4333-8333-333333333333/v1.pptx"
  },
  "correlationId": "correlation-uuid"
}
```

| Key | 의미 |
|---|---|
| `jobId` | 작업 고유 ID. 중복 처리 방지와 처리 결과 연결에 사용 |
| `taskType` | 삭제는 항상 `MATERIAL_DELETE` |
| `lessonId` | 자료가 속했던 강의 ID |
| `materialId` | 삭제할 문서·chunk·embedding을 찾는 기준 |
| `inputRef` | worker가 삭제할 원본의 MinIO `bucket + objectKey` |
| `materialVersion` | 재등록·삭제 순서 역전을 막는 단조 증가 버전 |

AI worker는 stale 여부를 DB에서 먼저 판정한 뒤 해당 `materialId`의 문서·chunk·embedding과 `inputRef` 원본 객체를 삭제한다. `materialVersion`은 삭제 범위가 아니라 늦게 도착한 작업의 순서를 판정하는 값이다. 두 대상의 삭제가 끝나야 `SUCCEEDED` callback을 보내며, Spring은 그 callback을 받은 뒤 자료의 공식 삭제 상태를 확정한다. 부분 실패 재처리를 위해 두 삭제는 모두 멱등해야 한다. 재등록은 새 `materialVersion`의 새 `objectKey`를 사용하므로 이전 delete가 새 원본을 삭제할 수 없다.

저장된 material version보다 낮은 delete는 stale 작업으로 거부한다. `INDEX v3 → DELETE v2`는 삭제하지 않고 실패 결과를 보내며, `DELETE v2 → INDEX v3`는 재등록으로 허용한다([canola ADR-0022](../decisions/canola/0022-material-index-delete-ordering.md)).

### 3-3. 챗봇 질문

```http
POST /internal/v1/rag/answers:stream
Accept: text/event-stream
Content-Type: application/json
Authorization: Bearer <internalServiceToken>
```

```json
{
  "requestId": "request-uuid",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "sessionId": "session-uuid",
  "question": "방금 무슨 내용이었어?",
  "contextTimeMs": 615000
}
```

| Key | 의미 |
|---|---|
| `requestId` | 한 번의 질문을 식별하는 고유 ID. SSE 응답에도 그대로 포함 |
| `lessonId` | PPTX 등 강의 자료의 검색 범위 |
| `sessionId` | 자막 검색 범위가 되는 실제 라이브 세션 ID |
| `question` | 사용자가 입력한 질문 원문 |
| `contextTimeMs` | 질문 당시 플레이어 위치. "방금" 문맥 검색 기준 |

#### Java 팀 인계 메모

현재 AI 작업 범위에서는 `backend/`를 수정하지 않는다. Java 팀은 아래 자료를 입력으로 삼아
자체 HTTP client와 Spring→FE proxy를 구현한다. 공유 계약의 정본은
[CONTRACT.md §3-6](../CONTRACT.md#3-6-spring--ai-api-근거-기반-qa-http--sse)이며, 세부 검증에는
[요청 JSON Schema](../../ai/contracts/schemas/rag-answer-request.schema.json),
[응답 이벤트 JSON Schema](../../ai/contracts/schemas/rag-answer-event.schema.json),
[공유 fixture](../../ai/contracts/fixtures/)를 사용한다.

- 이 Q&A 경로는 Redis Stream이 아니라 **Spring→ai-api 직접 HTTP + SSE**다.
- Java는 사설망의 `ai-api` base URL에 고정 경로
  `POST /internal/v1/rag/answers:stream`을 붙여 호출한다. 경로를 브라우저에 직접 노출하지 않는다.
- 현재 인증은 단명 JWT가 아니라 공유된 **고정 S2S bearer token**이다. Python의
  `AI_API_INTERNAL_TOKEN`과 같은 값을 Java 배포 설정에도 secret으로 주입하고, 저장소·로그·응답에는
  남기지 않는다.
- `requestId`와 `sessionId`는 1~128자 문자열이고 `lessonId`만 UUID 문자열이다. 요청에는 schema의
  다섯 필드만 보내며 ROI나 임의 필드를 추가하지 않는다.
- SSE header가 열리기 전에는 잘못된 요청 `400`, S2S 인증 실패 `401`, SSE `Accept` 누락 `406`,
  중복 `requestId` `409`, service 미조립·수용량 초과 `503`이 올 수 있다. Java의 사용자 API 상태 매핑은
  Java 팀이 정하되 upstream 오류 body나 credential을 그대로 노출하지 않는다.
- `200`이면 `Content-Type: text/event-stream`을 확인하고 §4-1 이벤트를 buffering·재직렬화하지 않고
  요청자에게 즉시 전달한다. FE 연결이 끊기면 upstream body도 닫아 Python의 retrieval·LLM 취소가
  전파되게 한다.

현재 endpoint·bearer 인증·request 검증과 BGE 질문 임베딩·PostgreSQL retrieval·GMS adapter 조립은
열려 있다. Java의 연결 확인 기준은 유효 요청의 `200 text/event-stream`과 정확히 하나의 terminal
event다. 로컬 빈 DB에서는 `answer.insufficient`가 정상이며, `503`은 runtime 설정/연결 실패 또는
수용량 초과로 취급한다. EC2 배포와 Spring proxy 자체 구현·공동 E2E는 Java 팀과 별도로 남아 있다.

#### 후속 ROI 입력 후보

MVP에서는 아래 값을 보내지 않는다. ROI 기능을 다시 채택할 때 별도 크기·MIME·보존 계약과 함께 검토할 후보 형식이다.

```json
{
  "roiImage": {
    "bucket": "chat-roi",
    "objectKey": "sessions/session-uuid/requests/request-uuid.png"
  }
}
```

| Key | 의미 |
|---|---|
| `bucket` | ROI 이미지가 저장된 MinIO bucket |
| `objectKey` | bucket 내부 ROI 이미지 경로 |

- `contextTimeMs`는 질문 시점의 실제 플레이어 위치다.
- Java는 `contextTimeMs`가 라이브 또는 녹화 시간 범위 안인지 검증한다.
- ROI 이미지 입력은 MVP 요청 schema에 허용하지 않는다.

### 3-4. 라이브 agent 명시 dispatch

> 결정: [canola ADR-0011](../decisions/canola/0011-live-agent-dispatch-lifecycle.md) · 정본 계약: [CONTRACT.md §3-5](../CONTRACT.md#3-5-spring--livekit--realtime-agent-명시-dispatch) · 동작 참고: [LiveKit named-agent dispatch 흐름](references/LIVEKIT-NAMED-AGENT-DISPATCH-FLOW.md)

Java가 권한과 `sessionId ↔ lessonId ↔ roomName` 관계를 검증한 뒤 LiveKit
AgentDispatchService에 명시 dispatch를 생성한다. 별도 Python
`POST /internal/v1/live-sessions` endpoint는 만들지 않는다.

```text
Spring
  └─ CreateDispatch
       ├─ room: "live-session-uuid"
       ├─ agentName: "liveclass-realtime-stt"
       └─ metadata: JSON 문자열
             ↓
          LiveKit가 available agent server 하나에 job 할당
             ↓
          Python ctx.job.metadata
```

metadata를 decode한 형태는 다음과 같다.

```json
{
  "contractVersion": "1",
  "sessionId": "session-uuid",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "instructorIdentity": "instructor:user-42",
  "correlationId": "request-or-trace-id"
}
```

| Key | 위치 | 의미 |
|---|---|---|
| `roomName` | `CreateDispatch.room` | agent가 입장할 LiveKit room 이름 |
| `agentName` | `CreateDispatch.agentName` | Python 등록값과 일치하는 dispatch name |
| `contractVersion` | metadata | metadata schema 버전 |
| `sessionId` | metadata | 라이브 실행 ID와 업무 멱등성 기준 |
| `lessonId` | metadata | 세션이 속한 강의 ID |
| `instructorIdentity` | metadata | 구독할 강사 participant identity |
| `correlationId` | metadata | Spring 시작 요청부터 Python job까지 추적 |

- Spring이 metadata의 송신자, Python 방별 job이 최종 수신자다. LiveKit는 내용을 해석하지 않고 전달한다.
- Spring은 `sessionId + agentName`당 `dispatchId` 하나만 저장한다.
- Spring은 DB unique constraint 또는 동등한 원자적 처리로 `sessionId + agentName` 중복
  `CreateDispatch` 자체를 막는다. 이것이 중복 Agent 생성의 1차 방어다.
- `sessionId`는 라이브 시작마다 Spring이 한 번 발급한 변경 불가능한 문자열 ID를 사용한다.
  dispatch metadata에는 1~128자의 영문자·숫자와 `._:-`만 허용하며 숫자 JSON 값, 경로 문자,
  앞뒤 공백을 보내지 않는다.
- Python Redis lease는 이미 생성된 중복 job이 STT pipeline과 자막 발행을 동시에 실행하지 못하게
  하는 2차 방어다. `agent:session:{sessionId}`를 job ID로 점유하고 heartbeat로 갱신하며,
  소유권을 잃으면 해당 job을 실패 처리한다. lease는 dispatch 생성 멱등성을 대신하지 않는다.
- `CreateDispatch` 성공은 mic 구독이나 STT 준비 완료를 의미하지 않는다.
- matching agent가 없거나 AI가 실패해도 영상·채팅은 계속 제공한다.
- LiveKit credential은 dispatch metadata에 넣지 않고 각 서버의 런타임 secret으로 관리한다.

### 3-5. 라이브 종료 전달

라이브 종료의 업무 권위자는 Spring이다. 강사의 `POST /live-sessions/{sessionId}/end`
요청을 받은 Spring이 `live_session`을 `ENDING`으로 전이하고 Python agent에 입력 종료를
요청한다. Python은 선택된 STT engine의 남은 delta를 발행한 뒤 `caption.stream.completed`를
`ai:captions:live`에 보낸다. Java가 `lastSequence`까지 저장·ACK한 것을 확인한 다음
Egress 종료와 LiveKit `DeleteRoom`을 수행한다. bounded flush timeout을 넘으면 누락 가능
범위를 기록하고 종료를 계속한다. room 부재 확인 뒤 `ENDED`로 전이하며 webhook만 기다리지 않는다.

| 사건 | 송신자 | 수신자 | 용도 |
|---|---|---|---|
| 라이브 종료 명령 | 강사 FE | Spring | 업무 종료 의사 |
| STT 입력 종료 | Spring | Python agent | 신규 audio 차단과 남은 delta flush |
| `caption.stream.completed` | Python agent | Java/Redis | `lastSequence`까지 발행 완료 |
| room 종료 명령 | Spring | LiveKit | 전체 participant 연결 종료 |
| room disconnect | LiveKit | Python agent | flush 이후 연결·자원 정리 |
| `room_finished` | LiveKit webhook | Spring | room 종료 확인·재조정 |
| `egress_ended` | LiveKit webhook | Spring | 녹화 산출물 상태 확인 |

- webhook은 전달 보장이 없으므로 코어 종료의 유일한 조건으로 사용하지 않는다.
- `room_finished`와 `egress_ended`를 같은 완료 사건으로 취급하지 않는다.
- Python의 readiness·정상 종료·실패는 `CONTRACT.md §3-2`의 라이브 Agent 서명 HTTP callback으로 통일한다. `caption.stream.completed`는 마지막 delta 범위를 나타내는 data-plane 완료 사건으로 유지한다.
- 강사 participant의 일시 퇴장은 명시적인 라이브 종료와 구분한다.

## 4. AI → Java

### 4-0. 라이브 Agent 상태 callback

Python은 LiveKit dispatch를 시작 명령으로 사용하고, 준비·실행·종료 결과만 다음 내부 endpoint로
보고한다. 이 endpoint는 사용자 API가 아니며 Spring Security의 일반 사용자 세션/CSRF 대상이 아니다.
Java endpoint가 배포되기 전 로컬 개발에서는 `SPRING_STATUS_CALLBACK_ENABLED=false`로 두고,
양쪽 계약 테스트가 준비된 환경에서만 `true`로 활성화한다. 운영에서는 활성화가 필수다.

```http
POST /internal/v1/ai/live-agent-status
Content-Type: application/json
Idempotency-Key: <eventId>
X-Correlation-Id: <dispatch metadata correlationId>
X-LiveClass-Timestamp: <epoch seconds>
X-LiveClass-Signature: v1=<hex HMAC-SHA256>
```

```json
{
  "eventId": "status-event-uuid",
  "eventType": "LIVE_AGENT_STATUS",
  "sessionId": "session-uuid",
  "jobId": "livekit-agent-job-id",
  "state": "STT_RUNNING",
  "occurredAt": "2026-07-21T15:00:00.000Z"
}
```

실패 payload만 `error`를 포함한다.

```json
{
  "eventId": "status-event-uuid",
  "eventType": "LIVE_AGENT_STATUS",
  "sessionId": "session-uuid",
  "jobId": "livekit-agent-job-id",
  "state": "FAILED",
  "occurredAt": "2026-07-21T15:00:01.000Z",
  "error": {
    "code": "AUDIO_SOURCE_FAILED",
    "message": "instructor audio stream failed",
    "retryable": true
  }
}
```

| 상태 | Python의 전이 증거 | Spring 권장 처리 |
|---|---|---|
| `ROOM_CONNECTED` | agent가 할당 room 연결을 완료 | job ID와 연결 시각 저장 |
| `WAITING_INSTRUCTOR` | room 연결 후 강사 microphone frame을 기다림 | 영상 강의는 유지하고 AI 준비 중 표시 가능 |
| `MIC_SUBSCRIBED` | 선택한 강사 microphone의 첫 frame 수신 | 강사 identity/track 선택 성공 기록 |
| `STT_RUNNING` | engine 시작 후 첫 frame 처리 진입 | AI 자막 상태를 실행 중으로 전이 |
| `STOPPING` | 신규 audio가 끝나고 engine flush 직전 | 종료 중 상태로 전이하되 room/Egress를 즉시 삭제하지 않음 |
| `SUCCEEDED` | flush, `EngineCompleted`, `caption.stream.completed` 발행 성공 | 마지막 sequence 소비 확인 절차 진행 |
| `FAILED` | audio, provider, Redis lease, callback 등 치명 실패 | AI만 실패 처리하고 영상·채팅·Spring 종료 경로는 유지 |

Python은 `ROOM_CONNECTED → WAITING_INSTRUCTOR → MIC_SUBSCRIBED → STT_RUNNING → STOPPING →
SUCCEEDED` 순서로 보고한다. 첫 frame 전 실패처럼 중간 상태를 달성하지 못하면 해당 상태는 생략하고
`FAILED`로 끝난다. 중복 job이 Redis lease 획득에 실패하면 `DUPLICATE_SESSION`으로 보고한다.
Spring은 callback의 `jobId`가 현재 owner job과 다른 경우 정상 owner 상태를 변경하지 않는다.

서명 원문은 `X-LiveClass-Timestamp + "." + raw UTF-8 request body`다. 양쪽의
`AI_CALLBACK_SECRET`으로 HMAC-SHA256을 계산해 lowercase hex로 만들고 `v1=`을 붙인다.
Spring 구현은 다음을 모두 수행해야 한다.

1. raw body를 보존한 상태에서 서명을 먼저 검증하고 constant-time 비교를 사용한다.
2. 서버 현재 시각과 timestamp 차이가 5분을 넘으면 replay로 거부한다.
3. `eventId`/`Idempotency-Key` 일치를 확인하고 event ID unique constraint로 중복 callback을 2xx 처리한다.
4. `sessionId`에 연결된 현재 dispatch의 `jobId`와 비교한다. 과거 job callback은 감사 로그만 남기고 현재 상태를 되돌리지 않는다.
5. 허용된 상태 전이만 반영한다. 같은 `jobId`에서 먼저 저장된 `SUCCEEDED` 또는 `FAILED`가 승자다. 응답 유실로 Python이 반대 terminal callback을 보내더라도 상태를 뒤집지 않고 감사 로그만 남긴다.
6. 응답은 저장까지 완료한 뒤 `204 No Content`, 검증 실패는 `401`, payload 오류는 `400`, 알 수 없는 session은 `404`를 사용한다.
7. callback 실패가 영상·채팅을 중단시키지 않도록 live session의 미디어 상태와 AI 상태를 분리한다.

MVP Python은 callback을 한 번 직접 호출하고 HTTP 오류를 job 실패로 전파한다. 자동 재시도와 durable
outbox는 후속 발전 방향이다. 따라서 Java 배포 전에 endpoint, secret 주입, 방화벽/DNS 연결과 위
상태 전이 테스트를 양쪽 fixture로 확인해야 한다.

`SUCCEEDED`는 자막 flush와 `caption.stream.completed` 발행이 끝났다는 업무 상태다. 그 뒤 listener,
HTTP client 또는 lease 해제 cleanup이 실패해 Python job이 비정상 종료되더라도 이미 저장된
`SUCCEEDED`를 `FAILED`로 되돌리지 않는다. cleanup 오류는 운영 로그와 metric으로 별도 추적한다.

### 4-1. 챗봇 SSE

Java는 Python 응답 전체를 기다리지 않고 각 이벤트를 FE로 즉시 전달한다.

```text
event: answer.delta
data: {"requestId":"request-uuid","text":"방금은 RAG의 검색 과정을"}

event: answer.done
data: {"requestId":"request-uuid","sources":[{"type":"CAPTION","sessionId":"session-uuid","startMs":550000,"endMs":590000}]}
```

| Event/Key | 의미 |
|---|---|
| `answer.delta` | 답변 일부가 생성될 때마다 반복 전송 |
| `text` | 이번 이벤트에서 새로 생성된 답변 조각 |
| `answer.done` | 답변 스트림이 정상 종료됐음을 알림 |
| `sources` | 답변 생성에 사용한 자막 또는 PPTX 근거 목록 |
| `requestId` | 원래 질문과 SSE 응답을 연결하는 ID |

자막 근거의 `startMs/endMs`는 해당 구간으로 이동할 때 사용한다. PPTX 근거는
`{"type":"PPTX","materialId":"33333333-3333-4333-8333-333333333333","page":4}` 형태로 보낸다. 강의 근거를 찾지 못한 경우는
기술 실패가 아니므로 다음 terminal event로 종료한다.

```text
event: answer.insufficient
data: {"requestId":"request-uuid","message":"강의에서 답변 근거를 찾지 못했습니다."}
```

기술 실패는 다음 terminal event로 종료한다.

| Source Key | 의미 |
|---|---|
| `type` | 근거 종류. `CAPTION` 또는 `PPTX` |
| `startMs`, `endMs` | `CAPTION`일 때 자막 시간 범위 |
| `materialId`, `page` | `PPTX`일 때 자료 ID와 페이지 번호 |

```text
event: answer.error
data: {"requestId":"request-uuid","code":"MODEL_TIMEOUT","message":"답변 생성에 실패했습니다.","retryable":true}
```

| Key | 의미 |
|---|---|
| `requestId` | 실패한 질문 ID |
| `code` | 안정적인 기계 판독용 오류 코드 |
| `message` | Java 또는 FE에 전달할 오류 설명 |
| `retryable` | 새 `requestId`로 재시도 가능한 오류인지 여부 |

### 4-2. 자막 Redis Streams

#### 출력 구분

| 출력 | Stream key | Java 처리 |
|---|---|---|
| 실시간 자막 delta | `ai:captions:live` | 해당 `sessionId`의 FE SSE로 즉시 전달 |
| Markdown 정제 자막(보류 후보) | `ai:captions:refined` | 2주차 재채택 시 DB upsert와 SSE 계약 확정 |

Stream key는 세션마다 만들지 않고 두 개로 고정한다. 각 entry의 `sessionId`로 강의 방을
구분한다.

| Stream | Java consumer group | Python RAG consumer group |
|---|---|---|
| `ai:captions:live` | `spring-live` | `ai-rag-live` |
| `ai:captions:refined` (보류 후보) | `spring-refined` | `ai-rag-refined` |

consumer group은 서로 독립적이므로 Java와 Python은 같은 entry를 각각 한 번씩 소비한다.
같은 consumer group 안의 여러 consumer는 entry를 나눠 처리하므로 Java와 Python이 같은 group을 공유하면 안 된다. Python의 `ai-rag-live` 소비자는 `sessionId`별 bounded rolling context를 만들어 “방금 무슨 말 했어?” 같은 실시간 질문에 사용한다.

Markdown 정제기는 이 consumer group으로 live Stream을 다시 읽지 않는다. room-bound
`realtime-agent` job 내부에서 STT task가 live delta를 bounded in-memory queue로 tee하고,
방별 single-flight refiner task는 보류된 설계 후보이며 현재 공유 계약이 아니다([canola ADR-0013](../decisions/canola/0013-room-bound-single-flight-refiner.md)).

#### 실시간 자막 delta

```json
{
  "eventId": "01JZ...",
  "type": "caption.delta",
  "contractVersion": "1",
  "sessionId": "session-uuid",
  "sttSessionId": "nemotron-session-id",
  "sequence": "42",
  "audioEndMs": "557000",
  "delta": "오늘은 LangGraph를"
}
```

| Key | 의미 |
|---|---|
| `eventId` | 중복 제거와 추적을 위한 이벤트 ID |
| `type` | `caption.delta` |
| `contractVersion` | payload 계약 버전 |
| `sessionId` | Java가 SSE 대상 강의 방과 저장 위치를 찾는 LiveClass 라이브 실행 ID |
| `sttSessionId` | Nemotron 내부 streaming session 추적 ID |
| `sequence` | 같은 `sessionId` 안에서 1부터 단조 증가하는 18자리 이하 십진 문자열 |
| `audioEndMs` | 이번 delta까지 인식한 세션 상대 audio 끝 위치. 18자리 이하 비음수 십진 문자열 |
| `delta` | 뒤에 추가할 모델 출력. 공백과 문장부호도 보존 |

Java는 entry를 다음 SSE로 변환한다.

```text
id: <redisEntryId>
event: caption.delta
data: {"sessionId":"session-uuid","sequence":42,"audioEndMs":557000,"delta":"오늘은 LangGraph를"}
```

Java는 Redis entry ID를 SSE `id`로 사용한다. 같은 entry가 재처리되면 FE는 이 ID로 중복
delta를 무시한다.

#### Markdown 정제 자막 (2주차 재검토로 보류)

```json
{
  "sessionId": "session-uuid",
  "blockId": "block-15",
  "startMs": 550000,
  "endMs": 620000,
  "markdown": "### RAG의 동작 방식\n\n- 관련 문서를 검색합니다.\n- 검색 결과를 LLM의 근거로 제공합니다."
}
```

| Key | 의미 |
|---|---|
| `sessionId` | Java가 DB와 SSE 대상 강의 방을 찾는 ID |
| `blockId` | 정제 자막 블록 ID. DB 중복 저장 방지에 사용 |
| `startMs` | 이 Markdown 블록이 다루는 강의 시작 위치 |
| `endMs` | 이 Markdown 블록이 다루는 강의 종료 위치 |
| `markdown` | 정제가 끝난 Markdown 문자열 |

- 하나의 Markdown block은 여러 실시간 자막 delta를 묶을 수 있다.
- Java는 `sessionId + blockId` 기준으로 DB에 upsert한다.
- DB 저장 후 `transcript.refined` SSE로 FE의 정제 자막 창에 전달한다.

#### 새 entry 알림과 ACK

별도의 알림 이벤트를 만들지 않는다. Java가 두 Stream을 `XREADGROUP ... BLOCK`으로
대기하면 AI의 `XADD` 시 Redis가 즉시 새 entry를 반환한다.

```text
Java: XGROUP CREATE ai:captions:live spring-live 0-0 MKSTREAM
AI:   XADD ai:captions:live * ...
Java: XREADGROUP GROUP spring-live java-1 BLOCK 5000 STREAMS ai:captions:live >
Java: XACK ai:captions:live spring-live <entryId>
```

```text
# 아래 refined 명령은 2주차 재채택 전에는 실행하지 않는다.
Java: XGROUP CREATE ai:captions:refined spring-refined 0-0 MKSTREAM
AI:   XADD ai:captions:refined * ...
Java: XREADGROUP GROUP spring-refined java-1 BLOCK 5000 STREAMS ai:captions:refined >
Java: XACK ai:captions:refined spring-refined <entryId>
```

- `XGROUP CREATE`: Java 시작 시 consumer group을 만든다. 이미 있으면 해당 오류는 무시한다.
- `XADD`: AI가 새 자막 entry를 추가한다.
- `BLOCK`: 새 entry가 없으면 Java 연결이 대기하고, 추가되는 즉시 깨어난다.
- `XACK`: Java가 처리를 완료했음을 기록한다.
- 실시간 delta는 Java의 FE 전달과 원본 저장이 끝난 뒤 ACK한다.
- 정제 자막은 DB upsert 완료 후 ACK한다.
- Java가 ACK 전에 종료되면 entry는 pending에 남는다. `XAUTOCLAIM` 회수는 후속 고려 사항이며 MVP 범위에서는 제외한다.
- Python RAG consumer도 각자 처리를 마친 후 자기 consumer group에서 ACK한다.
- Redis Stream은 ACK해도 entry를 자동 삭제하지 않는다.
- `XTRIM`은 consumer group 상태를 확인하지 않으므로 Java와 Python 양쪽 처리 시간을 고려해
  충분히 보존한다.

### 4-3. PPTX 처리 상태·결과

MVP에서 AI는 `POST /internal/v1/ai/jobs/status` 서명 HTTP callback으로 성공·실패 terminal 상태만 Spring에 보고한다.

worker 재시작 뒤 같은 RabbitMQ job이 재전달되면 같은 `eventId`로 callback이 다시 오되 `occurredAt`은 달라질 수 있다. Spring은 처리한 `eventId`의 body를 재적용·비교하지 않고 저장된 terminal 결과를 유지하며 HTTP 2xx를 반환한다.

```json
{
  "contractVersion": "1",
  "eventId": "event-status-1",
  "eventType": "AI_JOB_STATUS",
  "jobId": "job-uuid",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "materialVersion": 1,
  "status": "FAILED",
  "occurredAt": "2026-07-23T04:01:00Z",
  "error": {
    "code": "OBJECT_NOT_FOUND",
    "message": "자료 원본을 찾을 수 없습니다.",
    "retryable": false
  }
}
```

성공 payload에는 `error`를 넣지 않고 실패 payload에는 반드시 넣는다. 처리 개수, stage, progress,
bucket/objectKey, chunk ID는 Spring이 소비하지 않으므로 callback에 넣지 않는다. callback은 라이브
상태와 동일한 HMAC header와 5분 replay 제한을 사용한다.

아래 RabbitMQ `material.status` 설계는 durable 결과 재소비와 진행률이 필요할 때 도입할 **후속 후보**이며 MVP payload가 아니다.

```json
{
  "jobId": "job-uuid",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "operation": "REGISTER",
  "status": "PROCESSING",
  "stage": "EMBEDDING",
  "processed": 12,
  "total": 30,
  "message": null
}
```

| Key | 의미 |
|---|---|
| `jobId` | 원래 PPTX 등록·삭제 작업 ID |
| `materialId` | 처리 대상 자료 ID |
| `operation` | 처리 종류. `REGISTER` 또는 `DELETE` |
| `status` | 작업 상태. `PROCESSING`, `SUCCEEDED`, `FAILED` |
| `stage` | 현재 처리 단계 |
| `processed` | 현재 단계에서 처리한 항목 수 |
| `total` | 현재 단계에서 처리할 전체 항목 수. 아직 모르면 `null` |
| `message` | 추가 설명 또는 실패 이유. 없으면 `null` |

등록 작업의 `stage`는 다음 값을 사용한다.

```text
DOWNLOADING → PARSING → CHUNKING → EMBEDDING → SAVING → COMPLETED
```

삭제 작업은 `DELETING → COMPLETED`를 사용한다.

완료 이벤트:

```json
{
  "jobId": "job-uuid",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "operation": "REGISTER",
  "status": "SUCCEEDED",
  "stage": "COMPLETED",
  "processed": 30,
  "total": 30,
  "message": null
}
```

실패 이벤트:

```json
{
  "jobId": "job-uuid",
  "materialId": "33333333-3333-4333-8333-333333333333",
  "operation": "REGISTER",
  "status": "FAILED",
  "stage": "EMBEDDING",
  "processed": 12,
  "total": 30,
  "message": "임베딩 모델 호출에 실패했습니다."
}
```

- Java는 같은 `jobId`의 최신 상태로 화면과 DB를 갱신한다.
- `SUCCEEDED`와 `FAILED`는 종료 상태다. 종료 후 늦게 온 `PROCESSING`은 무시한다.
- 같은 단계에서는 기존 값보다 작은 `processed`를 무시한다.
- AI는 단계가 바뀔 때 상태 이벤트를 발행한다.
- 반복 작업은 매 항목마다 보내지 않고 10% 이상 진행되거나 1초가 지났을 때 발행한다.
- `SUCCEEDED`는 AI 결과 저장까지 끝난 뒤 발행한다.
- RabbitMQ publisher confirm을 받은 경우에만 상태 이벤트 발행 성공으로 간주한다.

## 5. 자막 저장·조회 책임

- AI는 뒤로가기·재생 위치 변경 이벤트를 받지 않는다.
- 실시간 delta는 Java가 SSE로 전달하고 원본을 DB에 저장한다.
- 정제 자막 entry는 AI의 **DB 저장 요청**이다.
- Java는 정제 자막을 `sessionId + blockId` 기준으로 upsert한다.
- DB에는 `sessionId`, `blockId`, `startMs`, `endMs`, `markdown`을 저장한다.
- Java가 정제 자막을 조회할 때는 `startMs` 오름차순으로 반환한다.
- 이후 뒤로가기·다시보기의 정제 자막 조회는 Java가 DB를 읽어 처리한다.
- Java가 저장된 자막을 읽기 위한 별도 Python API는 제공하지 않는다.

## 6. 합의할 항목

- Redis stream key 최종 이름
- ROI 이미지 최대 크기와 보존 시간
- "방금" 질문의 기본 검색 시간 범위
