# CONTRACT.md — 공유 계약 (정본)

> 📍 하네스 개요: [docs/harness/README.md](harness/README.md) · 정본 규칙: [AGENTS.md](../AGENTS.md) · 아키텍처: [ARCHITECTURE.md](ARCHITECTURE.md)
>
> **FE↔Spring**, **Spring→LiveKit→AI(explicit dispatch)**, **Spring↔AI(RabbitMQ/HTTP)**, **AI→Spring(Redis Streams/callback)** 이 동시에 지켜야 어긋나지 않는 계약. 한쪽이 바꾸면 다른 쪽이 깨지는 항목만.
> (구 화상회의 명세 [SPEC.md](legacy/SPEC.md)는 참고용 — [decisions/songjeongki/0003](decisions/songjeongki/0003-greenfield-redesign.md))

---

## 1. 필드명 규칙 — camelCase 통일
> 근거: [decisions/songjeongki/0001](decisions/songjeongki/0001-field-name-camelcase.md) (팀 자체 컨벤션)
- **API JSON·이벤트 필드명은 `camelCase`**. 예: `courseId`·`lessonId`·`sectionId`·`startMs`·`hlsManifestKey`·`isPublished`.
- **DB 컬럼은 snake_case 허용**, DTO/응답/이벤트로 노출되는 순간 camelCase.
- URL에 노출되는 도메인 식별자인 `courseId`·`lessonId`·`materialId`는 JSON에서 UUID 문자열로 전달하고 DB에서는 PostgreSQL native `uuid`로 저장한다([songjeongki ADR-0018](decisions/songjeongki/0018-pk-strategy-uuid-bigint-hybrid.md)). `materialVersion`·`page`·시간 값 같은 내부 순서·위치 값은 정수다.

## 2. REST API (`/api`, Spring 소유)
| 도메인 | 예시 | 비고 |
|---|---|---|
| 인증 | `POST /auth/login`·`/auth/signup`·`/auth/logout` | 상태코드: 생성 201·중복 409·인증실패 401·권한 403. **HttpOnly 쿠키 세션(Redis 저장)** — FE는 `withCredentials`, `Authorization: Bearer` 미사용. 변경요청 CSRF 토큰([decisions/songjeongki/0014](decisions/songjeongki/0014-auth-redis-session-cookie.md)) |
| 카탈로그 | `GET /courses`·`GET /courses/{id}` | 검색·필터·페이지네이션 |
| 강좌(강사) | `POST/PATCH /instructor/courses`·`.../sections`·`.../curriculum/order` | 소유권 검증 |
| 강의 | `POST /instructor/sections/{id}/lessons`·`PATCH /instructor/lessons/{id}` | status: DRAFT/AI_NOT_READY/READY/PUBLISHED |
| 자료 | `POST /instructor/lessons/{id}/materials` (PPTX) | presigned→MinIO. **영상 업로드 없음** |
| 다시보기 | `GET /lessons/{id}/playback` | 녹화(Egress) HLS URL 발급(재생 인증 seam) |
| 학습 | `GET /lessons/{id}/learning-context`·`PUT /lessons/{id}/progress`·`POST .../bookmarks` | |
| 자막/용어 | `GET /lessons/{id}/transcript`·`/glossary` | 게시본(core) |
| AI | `POST /lessons/{id}/ai/questions:stream`(SSE)·`/ai/terms:explain` | Spring이 권한·정책 후 ai-api 중계 |
| 퀴즈 | `GET /lessons/{id}/quizzes`·`POST /quizzes/{id}/attempts` | 결정론 채점 |
| 채팅 | `GET/POST /lessons/{id}/messages` | 가명, WS 실시간 + REST 보완 |
| 라이브 | `POST /live-sessions/{id}/start`·`/token`·`/end` | 시작(토큰+Egress 녹화 시작)·LiveKit 토큰(publish/subscribe)·종료 |

## 3. 내부 계약 (확정 인터페이스)

### 3-1. Spring → AI 배치 잡 (RabbitMQ)

PPTX MVP 잡 envelope는
`{ contractVersion, jobId, idempotencyKey, taskType, tenantId, courseId, lessonId, materialId, materialVersion, inputRef, correlationId }`를 사용한다.

- Spring은 durable direct exchange `ai.material.jobs`에 routing key `material.job`으로 발행한다.
- 메시지는 `contentType=application/json`, `deliveryMode=persistent`로 발행하고 publisher confirm을 받은 뒤에만 outbox 발행 완료로 기록한다.

- `taskType`: `MATERIAL_INDEX|MATERIAL_DELETE`. 다운로드·파싱·청킹·임베딩은 `MATERIAL_INDEX` 한 job의 worker 내부 stage이며 별도 RabbitMQ job으로 쪼개지 않는다.
- `inputRef`: `{ bucket, objectKey }`. index와 delete 모두 필수다. `objectKey`는 `materialVersion`별로 불변이며 재등록할 때 기존 key를 덮어쓰지 않는다. delete worker가 object storage 원본과 해당 material의 AI index를 함께 제거하므로 Spring은 원본을 먼저 삭제하지 않는다.
- `materialVersion`: 같은 material의 재등록·삭제 순서 역전을 거부하기 위한 단조 증가 version이다.
- `courseId`, `lessonId`, `materialId`: Spring 도메인 PK를 표현하는 UUID 문자열이다. AI `job_run`·`material_version`에서도 문자열 컬럼이 아니라 native `uuid`로 저장한다.
- 같은 material 작업은 직렬화한다. 저장된 version보다 낮은 `MATERIAL_DELETE`는 stale 작업으로 거부하고, stale이 아닌 delete만 해당 material의 모든 AI index와 `inputRef` 원본을 삭제한다. 더 높은 version의 후속 index는 재등록으로 허용한다([canola ADR-0022](decisions/canola/0022-material-index-delete-ordering.md)).
- Spring은 outbox로 발행 신뢰성을 보장하고 AI worker는 `idempotencyKey`를 멱등 처리한다.
- 라이브 STT는 배치가 아니며 Redis Streams §3-3을 사용한다. 트랜스코드는 없고 VOD는 Egress 녹화다.

### 3-2. AI → Spring callback (HTTP, 서명)

PPTX ingestion 결과는 `POST /internal/v1/ai/jobs/status`로 보고하며
`{ contractVersion, eventId, eventType: "AI_JOB_STATUS", jobId, lessonId, materialId, materialVersion, status, occurredAt, error? }`를 사용한다.

- `status`: `SUCCEEDED|FAILED`만 사용한다. 진행률 callback은 MVP에서 보내지 않는다.
- `error`: 실패일 때만 `{ code, message, retryable }`를 포함하고 성공 payload에는 금지한다.
- 늦게 도착한 index/delete가 단조 증가 `materialVersion`을 역전하면 `error.code=STALE_MATERIAL_VERSION`으로 실패한다.
- chunk/embedding ID, 처리 개수, bucket/objectKey는 Spring이 소비하지 않으므로 결과에 넣지 않는다.
- Spring은 `eventId`로 callback을 멱등 처리하고 현재 material version과 다른 늦은 결과가 공식 상태를 되돌리지 못하게 한다.
- AI worker는 callback 성공 전 RabbitMQ 원 메시지를 ACK하지 않으므로 같은 `jobId`의 callback이 다시 도착할 수 있다. Spring은 HTTP 2xx로 멱등 처리 완료를 응답한다.
- worker 재시작 뒤 재전달되면 같은 `eventId`의 `occurredAt`이 달라질 수 있다. Spring은 이미 처리한 `eventId`면 body를 다시 적용하거나 비교하지 않고 기존 terminal 결과를 유지한 채 HTTP 2xx를 반환한다.
- PPTX ingestion의 MVP 결과 transport는 서명 HTTP callback이며 RabbitMQ 결과 event는 후속 확장이다.

라이브 Agent의 readiness·종료·실패도 동일한 서명 HTTP callback transport를 사용한다.

- endpoint: `POST /internal/v1/ai/live-agent-status`
- payload: `{ eventId, eventType: "LIVE_AGENT_STATUS", sessionId, jobId, state, occurredAt, error? }`
- `state`: `ROOM_CONNECTED|WAITING_INSTRUCTOR|MIC_SUBSCRIBED|STT_RUNNING|STOPPING|SUCCEEDED|FAILED`
- `error`: 실패일 때만 `{ code, message, retryable }`
- headers: `Idempotency-Key=<eventId>`, `X-Correlation-Id`, `X-LiveClass-Timestamp=<epochSeconds>`, `X-LiveClass-Signature=v1=<hexHmacSha256>`
- 서명 원문: UTF-8 bytes의 `timestamp + "." + rawRequestBody`, 공유 secret은 `AI_CALLBACK_SECRET`

PPTX 결과 callback도 동일한 `Idempotency-Key`, `X-Correlation-Id`, timestamp, HMAC header와 5분
replay 제한을 사용한다.

Spring은 timestamp 허용 오차를 5분으로 제한하고 constant-time signature 비교 후 `eventId`를 멱등 처리한다. 시작 명령은 계속 §3-5의 LiveKit explicit dispatch가 담당한다.
같은 `jobId`에서 서로 다른 terminal callback이 도착하면 Spring이 먼저 저장한 `SUCCEEDED` 또는 `FAILED`가 최종 상태다. 이후 반대 terminal event는 감사 로그와 event 멱등 기록만 남기고 상태를 뒤집지 않는다.

### 3-3. AI → Spring 실시간 (Redis Streams, STT/자막)
라이브 자막은 고정 Stream `ai:captions:live`에 append-only 이벤트로 발행한다([canola ADR-0012](decisions/canola/0012-live-caption-delta-stream-contract.md)).

- delta: `caption.delta { eventId, type, contractVersion, sessionId, sttSessionId, sequence, audioEndMs, delta }`
- 종료: `caption.stream.completed { eventId, type, contractVersion, sessionId, lastSequence, audioEndMs, reason }`
- `sessionId`는 한 번의 LiveClass 라이브 실행을 나타내는 변경 불가능한 문자열 ID이며 Stream entry의 라우팅·저장 기준이다. dispatch metadata에서는 1~128자의 영문자·숫자와 `._:-`만 허용하고 숫자 JSON 값이나 앞뒤 공백을 허용하지 않는다.
- `sequence`는 1부터 같은 `sessionId` 안에서 단조 증가한다. `sequence`·`lastSequence`·`audioEndMs`는 선행 0 없는 18자리 이하 십진 문자열이며, `lastSequence`와 `audioEndMs`만 `"0"`을 허용한다. 모든 값이 교차 언어 signed 64-bit 범위에 안전하도록 19자리 값은 거부한다. 공백과 문장부호도 유효한 `delta`다.
- Java는 `spring-live`, Python 실시간 Q&A는 `ai-rag-live`라는 **서로 다른 consumer group**을 사용해 같은 entry를 각각 모두 소비한다. 같은 group의 consumer끼리는 entry를 나눠 처리한다.
- Java가 live delta 원본을 저장한다. Python은 자막을 DB에 중복 저장하지 않는다.
- Markdown 정제본은 2주차 재검토까지 이 확정 계약에서 제외한다. 실시간 `ai:captions:live`와 섞지 않는다.
- Markdown 정제기의 room-bound single-flight 방식은 보류된 설계 후보다([canola ADR-0013](decisions/canola/0013-room-bound-single-flight-refiner.md)). 실행 위치·payload·저장 계약을 다시 채택하기 전에는 공유 런타임 계약으로 보지 않는다.
- Stream retention은 MVP 실측 뒤 consumer progress·lag·안전 여유를 반영해 정한다. 고정 `MAXLEN ~ N`만으로 자르지 않으며 pending `XAUTOCLAIM`과 Redis 용량 경보는 MVP 후속 고려 사항이다.

### 3-4. FE ↔ Spring WebSocket
- **자막 채널**(세션/강의별): caption 이벤트 push.
- **채팅 채널**: `chat_message { lessonId, userId, sessionMs, text, alias }`.
- 시간은 전부 **세션 상대 ms**.

### 3-5. Spring → LiveKit → realtime-agent (명시 dispatch)

라이브 시작의 업무 권위자는 Spring이다. Spring은 권한과 `sessionId ↔ lessonId ↔ roomName` 관계를 검증한 뒤 LiveKit AgentDispatchService에 명시 dispatch를 생성한다([canola ADR-0011](decisions/canola/0011-live-agent-dispatch-lifecycle.md)).

- dispatch: `room=roomName`, `agentName=liveclass-realtime-stt`
- decoded metadata: `{ contractVersion, sessionId, lessonId, instructorIdentity, correlationId }`
- `lessonId`는 Spring lesson PK의 UUID 문자열이고, `sessionId`는 §3-3과 같은 기존 문자열 식별자다.
- 송수신: Spring이 metadata 생성 → LiveKit가 opaque string으로 job에 전달 → Python이 `ctx.job.metadata`로 소비
- 멱등성: Spring이 `sessionId + agentName`당 하나의 `dispatchId`만 영속화
- Python 2차 방어: 앱 Redis의 `agent:session:{sessionId}` lease를 획득한 job만 자막 발행
- 준비 상태: `CreateDispatch` 성공은 STT 준비 완료가 아니다. job running, room connected, mic subscribed, STT running을 구분
- degraded: matching agent가 없거나 AI가 실패해도 영상·채팅·종료 경로는 유지

라이브 종료도 Spring이 결정한다. Spring은 `POST /live-sessions/{id}/end` 처리에서 업무 상태를 `ENDING`으로 전이하고 Python에 입력 종료를 요청한다. Python은 남은 delta를 flush한 뒤 `caption.stream.completed`를 발행한다. Java가 `lastSequence`까지 저장·ACK한 것을 확인한 다음 Egress 종료와 LiveKit `DeleteRoom`을 수행하고, room 부재를 확인하면 `ENDED`로 전이한다. flush는 bounded timeout을 두며 timeout 시 누락 가능 범위를 기록하고 코어 종료는 계속한다. `room_finished`와 `egress_ended` webhook은 Spring의 확인·재조정용 보조 신호다.

### 3-6. Spring → ai-api 근거 기반 Q&A (HTTP + SSE)

- 내부 endpoint: `POST /internal/v1/rag/answers:stream`
- 인증: Spring 전용 S2S bearer token. 브라우저는 ai-api를 직접 호출하지 않는다.
- request: `{ requestId, lessonId, sessionId, question, contextTimeMs }`. ROI 이미지는 MVP에서 제외한다.
- Spring은 `core` 정본으로 수강 권한과 `lessonId ↔ sessionId` 관계를 검증한 뒤 호출한다. ai-api는 전달받은 lesson으로 PPTX를, session으로 자막을 각각 제한하고 반환 evidence scope를 다시 검사한다.
- stream은 `answer.delta`를 0회 이상 보낸 뒤 terminal event를 정확히 하나 보낸다.
- terminal event: 근거 있는 정상 완료 `answer.done`, 강의 근거 부족 `answer.insufficient`, 기술 실패 `answer.error`.
- `answer.done.sources`: PPTX는 `{ type: "PPTX", materialId, page }`, 자막은 `{ type: "CAPTION", sessionId, startMs, endMs }`.
- `lessonId`와 PPTX source의 `materialId`는 UUID 문자열이다. `sessionId`는 기존 1~128자 영문자·숫자·`._:-` 문자열 식별자 계약을 유지하며 `page`·`contextTimeMs`는 정수다.
- `answer.error`: `{ requestId, code, message, retryable }`. 내부 예외나 credential을 노출하지 않는다.
- terminal event 뒤 추가 event를 보내지 않으며 Spring 연결 종료 시 retrieval·LLM 작업을 취소한다.

## 4. 스키마 소유권 (공동수정 금지)
- `core` = Spring 단독 쓰기, `ai` = Python 단독 쓰기. AI 후보(ai)→강사 게시→core read model. 상세: [ARCHITECTURE.md](ARCHITECTURE.md) 도메인 모델.

## 5. 기능 ↔ 오너 맵 (CP 기준)
| CP | 영역 | 오너 | 계약 |
|---|---|---|---|
| CP0 | 인증·강좌·live_session | _미정_ | §2 |
| CP1 | 라이브 미디어(LiveKit·채팅) | _미정_ | §2 라이브, §3-4 |
| CP2 | 라이브 자막(STT) | _미정_ | §3-3, §3-5 |
| CP3 | 용어·RAG | _미정_ | §2 AI, §3-1, §3-2 |
| CP4 | 녹화·다시보기(Egress) | _미정_ | §2 다시보기, §3-1 |
| CP5 | 퀴즈·따라잡기 | _미정_ | §2 |

## 6. 계약 변경 절차
1. 변경 전 오너 합의 → 확정은 [decisions/](decisions/)에 ADR.
2. 걸린 양쪽(FE·BE 또는 Spring·AI)을 함께 수정.
3. 이 문서·관련 계약 테스트 갱신. MR 체크리스트 계약 항목 체크.
