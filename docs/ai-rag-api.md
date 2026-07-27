# Spring ↔ AI RAG SSE API

| 항목 | 값 |
|---|---|
| 문서 버전 | `0.1` |
| 상태 | **Draft — Spring·RAG 담당자 검토용** |
| 대상 | 로컬/Docker MVP의 Spring → `ai-api` 내부 호출 |
| Endpoint | `POST /internal/v1/rag/answers:stream` |
| Transport | HTTP request + Server-Sent Events response |
| 인증 | `HS256` 단명 JWT (`Authorization: Bearer`) |
| 관련 결정 | [ADR-0023](decisions/canola/0023-spring-to-ai-rag-jwt-contract.md) |

> 이 문서는 RAG 담당자가 일차 구현 기준으로 사용할 수 있는 후보 계약이다. Spring 담당자가 검토·채택하기
> 전에는 루트 [`CONTRACT.md`](CONTRACT.md)의 확정 공유 계약이 아니다. 양측 합의 뒤 `CONTRACT.md`와 양측
> 계약 테스트를 함께 갱신한다.

## 1. 한눈에 보는 계약

| 구분 | Spring 책임 | `ai-api` 책임 |
|---|---|---|
| 사용자 권한 | 로그인·수강·레슨/세션 관계·비용 정책 확인 | 사용자 세션을 직접 해석하지 않음 |
| 내부 인증 | 공유 secret으로 60초 JWT 발급 | 같은 secret으로 서명·claim·만료 검증 |
| 요청 | camelCase JSON과 새 `requestId` 전송 | body 검증, 자료·자막 evidence scope 재검증 |
| 답변 | SSE를 버퍼링하지 않고 호출자에게 중계 | delta 뒤 terminal event 하나로 종료 |
| 취소 | 브라우저 연결 종료 시 AI upstream 취소 | iterator·모델 stream까지 취소 전파 |
| 재시도 | 새 JWT와 새 `requestId`로 다시 호출 | 같은 `requestId`는 `409` 거부 |

현재 구현 상태는 다음과 같다.

| 영역 | 상태 |
|---|---|
| 요청 body·HTTP 상태·SSE event | Python 구현·테스트 존재 |
| Redis caption·pgvector/BGE·GMS runtime | Python 구현·테스트 존재 |
| Spring→AI 실제 JWT 인증기 | **미구현 — 현재 production entrypoint는 `503`** |
| Spring proxy/client | 이 문서 채택 후 Spring 담당 구현 |

## 2. 호출 흐름

```mermaid
sequenceDiagram
    participant C as Browser
    participant S as Spring
    participant A as ai-api
    participant R as Retrieval / Model

    C->>S: RAG 질문 (사용자 세션)
    S->>S: 인증·수강·lesson/session·비용 정책 확인
    S->>S: HS256 JWT 발급 (60초)
    S->>A: POST /internal/v1/rag/answers:stream
    A->>A: JWT·Accept·body 검증
    A->>R: PPTX·자막 검색 후 답변 생성
    R-->>A: answer delta
    A-->>S: SSE answer.delta 0..N
    A-->>S: terminal event 1개
    S-->>C: SSE 그대로 중계
```

브라우저는 Python을 직접 호출하지 않는다. Browser→Spring 공개 endpoint의 URL·사용자 오류 변환은 이 문서의
범위가 아니며 Spring 공개 API 계약에서 별도로 정한다.

## 3. 네트워크와 주소

### 3.1 Base URL

| 실행 형태 | Spring에서 사용하는 예시 |
|---|---|
| 같은 Docker network | `http://ai-api:8010` |
| 두 프로세스를 같은 host에서 실행 | `http://127.0.0.1:8010` |

로컬 MVP는 내부 HTTP를 허용한다. 대신 `ai-api`를 인터넷에 공개하지 않는다.

- Docker에서는 가능하면 host `ports`를 열지 않고 내부 network에서만 접근한다.
- host port가 필요하면 `127.0.0.1:8010`에만 bind한다.
- 브라우저·외부 nginx가 `/internal/*`를 직접 proxy하지 않는다.

### 3.2 Spring 설정

```env
AI_API_BASE_URL=http://ai-api:8010
AI_INTERNAL_JWT_SECRET=<32바이트 이상 랜덤값>
```

### 3.3 Python 설정

```env
AI_INTERNAL_JWT_SECRET=<Spring과 같은 값>
```

`AI_INTERNAL_JWT_SECRET`은 저장소에 커밋하지 않고 다음 값과 공유하지 않는다.

- 사용자 세션 secret
- LiveKit API secret
- AI callback secret
- GMS·BGE API key

issuer·audience·scope·TTL은 후보 v0.1의 고정 계약값이므로 환경변수로 늘리지 않는다.

## 4. 내부 인증

### 4.1 선택한 방식

| 항목 | 값 |
|---|---|
| JWS algorithm | `HS256`만 허용 |
| 공유 secret | 32바이트 이상 랜덤값 |
| issuer | `liveclass-backend` |
| audience | `liveclass-ai-api` |
| scope | `rag:answer` |
| token TTL | 60초 |
| clock skew | 최대 5초 |
| `nbf` | 사용하지 않음 |
| `jti`·replay 저장소 | MVP에서 사용하지 않음 |
| resource ID claim | MVP에서 사용하지 않음; ID는 request body에만 존재 |

`HS256`은 Spring과 Python이 같은 secret을 가지므로 Python도 기술적으로 token을 발급할 수 있다. 로컬 MVP에서는
서비스가 같은 host·내부 network에서 실행된다는 전제로 이 위험을 수용한다. 운영에서 trust domain을 분리할 때
검증기 내부를 `RS256` 또는 JWKS 방식으로 교체한다. HTTP body와 SSE 계약은 바꾸지 않는다.

### 4.2 Request header

```http
Authorization: Bearer <signed-jwt>
```

JWT header의 `alg`는 반드시 `HS256`이어야 한다. 검증기는 token header가 제시한 임의 알고리즘을 따라가지 않고
허용 목록을 코드에서 `HS256` 하나로 고정한다. `kid`와 custom `typ`은 사용하지 않는다.

### 4.3 JWT claims

```json
{
  "iss": "liveclass-backend",
  "aud": "liveclass-ai-api",
  "scope": "rag:answer",
  "iat": 1785120000,
  "exp": 1785120060
}
```

| Claim | 타입 | 필수 | 발급 규칙 | Python 검증 |
|---|---|---:|---|---|
| `iss` | string | O | `liveclass-backend` | 정확히 일치 |
| `aud` | string | O | `liveclass-ai-api` | 정확히 일치 |
| `scope` | string | O | `rag:answer` | 정확히 일치 |
| `iat` | integer NumericDate | O | 발급 시각, UTC Unix seconds | 현재보다 5초 초과 미래면 거부 |
| `exp` | integer NumericDate | O | `iat + 60` | 만료 및 `0 < exp-iat <= 60` 검증 |

추가 claim은 권한 판단에 사용하지 않는다. JWT는 암호화되지 않으므로 질문·사용자 ID·API key를 넣지 않는다.

### 4.4 검증 순서

`ai-api`는 RAG adapter를 호출하기 전에 다음 순서로 검증한다.

1. 인증기와 `AI_INTERNAL_JWT_SECRET`이 설정되어 있는지 확인한다. 미설정이면 `503`이다.
2. 단일 `Authorization: Bearer <token>` 형식인지 확인한다.
3. 허용 알고리즘을 `HS256`으로 고정해 signature를 검증한다.
4. `iss`, `aud`, `scope`, `iat`, `exp`의 존재·타입·값을 검증한다.
5. request body를 검증한다.
6. `Accept`에 `text/event-stream`이 포함됐는지 확인한다.
7. `requestId`를 확보한 뒤 retrieval/model을 호출한다.

인증 실패 응답은 상세 원인을 구분하지 않는다. JWT 원문과 secret은 로그에 남기지 않는다.

## 5. RAG stream 요청

### 5.1 Endpoint

```http
POST /internal/v1/rag/answers:stream
```

### 5.2 Headers

| Header | 필수 | 값 |
|---|---:|---|
| `Authorization` | O | `Bearer <HS256 JWT>` |
| `Content-Type` | O | `application/json` |
| `Accept` | O | `text/event-stream`을 포함 |

`Accept: text/event-stream; charset=utf-8` 또는 복수 media type 안의 `text/event-stream`도 허용한다.

### 5.3 Body

```json
{
  "requestId": "request-1",
  "lessonId": "11111111-1111-4111-8111-111111111111",
  "sessionId": "33333333-3333-4333-8333-333333333333",
  "question": "방금 설명한 개념은 무엇인가요?",
  "contextTimeMs": 615000
}
```

| Field | 타입·제약 | 의미 |
|---|---|---|
| `requestId` | string, 1~128자 | 호출 추적·중복 방지 ID. Spring은 UUID 사용을 권장 |
| `lessonId` | canonical UUID string | PPTX와 자막 evidence가 속해야 하는 레슨 |
| `sessionId` | 소문자 canonical UUID string | 최신 caption attempt를 찾는 라이브 세션 |
| `question` | string, 1~4,000자 | 사용자 질문. 임의 trim하지 않음 |
| `contextTimeMs` | integer, 0 이상 | 최신 STT attempt의 `streamElapsedMs` 기준 질문 시점 |

정의되지 않은 field는 `400`으로 거부한다. JSON field 이름은 camelCase다.

### 5.4 `contextTimeMs` 좌표

현재 Python caption context는 session 전체 시간이 아니라 최신 `(sessionId, sttSessionId)` attempt의
`streamElapsedMs`를 사용한다. 따라서 Spring이 가진 session-relative ms를 그대로 보내면 안 된다.

Spring은 최신 attempt의 `AUDIO_STARTED` anchor를 이용해 다음처럼 변환한다.

```text
attemptOffsetMs = AUDIO_STARTED 벽시계 - live_session.started_at
contextTimeMs   = max(0, sessionTimeMs - attemptOffsetMs)
```

anchor가 아직 없으면 `contextTimeMs=0`으로 호출할 수 있다. 이 경우 caption evidence가 비어도 PPTX evidence가
있으면 답변할 수 있다. attempt가 재시작되면 `sttSessionId`와 좌표가 0부터 다시 시작한다. 자세한 anchor 계약은
[songjeongki ADR-0040](decisions/songjeongki/0040-caption-delta-contract.md)을 따른다.

이 attempt-local 좌표는 로컬 MVP의 한계다. VOD와 multi-attempt 정밀 seek를 지원할 때 session-relative 좌표로
통합하는 후속 계약이 필요하다.

### 5.5 전체 요청 예시

```http
POST /internal/v1/rag/answers:stream HTTP/1.1
Host: ai-api:8010
Authorization: Bearer eyJhbGciOiJIUzI1NiJ9...
Content-Type: application/json
Accept: text/event-stream

{
  "requestId": "request-1",
  "lessonId": "11111111-1111-4111-8111-111111111111",
  "sessionId": "33333333-3333-4333-8333-333333333333",
  "question": "방금 설명한 개념은 무엇인가요?",
  "contextTimeMs": 615000
}
```

## 6. SSE 응답

### 6.1 Response headers

정상 요청은 다음 header와 함께 `200`으로 stream을 시작한다.

```http
HTTP/1.1 200 OK
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache, no-transform
X-Accel-Buffering: no
```

Spring은 전체 응답을 모아서 JSON으로 변환하지 않고 frame 단위로 중계한다.

### 6.2 Frame 형식

각 frame은 정확히 named event 한 줄과 JSON data 한 줄, 빈 줄로 구성한다.

```text
event: answer.delta
data: {"requestId":"request-1","text":"RAG는 "}

```

MVP에서는 SSE `id`와 `retry` field, heartbeat comment를 사용하지 않는다.

### 6.3 Event 목록

| Event | 횟수 | Data | 의미 |
|---|---:|---|---|
| `answer.delta` | 0..N | `{requestId,text}` | 답변 문자열 조각 |
| `answer.done` | terminal 1 | `{requestId,sources}` | 근거가 있는 정상 완료 |
| `answer.insufficient` | terminal 1 | `{requestId,message}` | 근거 부족으로 모델 미호출 |
| `answer.error` | terminal 1 | `{requestId,code,message,retryable}` | stream 시작 후 안전하게 정제한 실패 |

한 stream은 다음 규칙을 지킨다.

```text
answer.delta* → answer.done | answer.insufficient | answer.error
```

- terminal event는 정확히 하나다.
- `answer.error`는 일부 `answer.delta` 뒤에도 올 수 있다.
- client disconnect/cancellation이면 terminal event를 억지로 만들지 않고 작업을 취소한다.
- 모든 event의 `requestId`는 request body와 같다.

### 6.4 `answer.delta`

```text
event: answer.delta
data: {"requestId":"request-1","text":"설명한 개념은 "}

```

| Field | 타입·제약 |
|---|---|
| `requestId` | request와 같은 string |
| `text` | 1~10,000자 |

`text` 조각의 경계를 단어·문장 경계로 가정하지 않는다. Spring과 브라우저는 수신 순서대로 이어 붙인다.

### 6.5 `answer.done`

```text
event: answer.done
data: {"requestId":"request-1","sources":[{"type":"PPTX","materialId":"22222222-2222-4222-8222-222222222222","page":4},{"type":"CAPTION","sessionId":"33333333-3333-4333-8333-333333333333","sttSessionId":"provider-attempt-1","startMs":55000,"endMs":59000}]}

```

`sources`는 1개 이상이며 최초 evidence 순서를 보존하고 중복 제거한다.

#### PPTX source

```json
{
  "type": "PPTX",
  "materialId": "22222222-2222-4222-8222-222222222222",
  "page": 4
}
```

| Field | 타입·제약 |
|---|---|
| `type` | `PPTX` |
| `materialId` | UUID string |
| `page` | 1 이상의 integer |

#### Caption source

```json
{
  "type": "CAPTION",
  "sessionId": "33333333-3333-4333-8333-333333333333",
  "sttSessionId": "provider-attempt-1",
  "startMs": 55000,
  "endMs": 59000
}
```

| Field | 타입·제약 | 의미 |
|---|---|---|
| `type` | `CAPTION` | discriminator |
| `sessionId` | canonical UUID string | 요청한 session |
| `sttSessionId` | safe identifier, 1~128자 | 자막 attempt |
| `startMs` | 0 이상의 integer | attempt-local 시작 `streamElapsedMs` |
| `endMs` | `startMs` 이상의 integer | attempt-local 종료 `streamElapsedMs` |

### 6.6 `answer.insufficient`

```text
event: answer.insufficient
data: {"requestId":"request-1","message":"강의에서 답변 근거를 찾지 못했습니다."}

```

PPTX와 caption evidence가 모두 충분하지 않을 때 모델을 호출하지 않고 종료한다. 이는 장애가 아니므로 retry하지
않는다.

### 6.7 `answer.error`

```text
event: answer.error
data: {"requestId":"request-1","code":"MODEL_TIMEOUT","message":"모델 응답 시간이 초과되었습니다.","retryable":true}

```

| Code | Message | `retryable` |
|---|---|---:|
| `RETRIEVAL_TIMEOUT` | 강의 근거 검색 시간이 초과되었습니다. | `true` |
| `EMBEDDING_TIMEOUT` | 강의 근거 변환 시간이 초과되었습니다. | `true` |
| `EMBEDDING_UNAVAILABLE` | 강의 근거 검색 서비스에 연결할 수 없습니다. | `true` |
| `EMBEDDING_CONFIGURATION_ERROR` | 강의 근거 검색 설정을 확인해 주세요. | `false` |
| `MODEL_TIMEOUT` | 모델 응답 시간이 초과되었습니다. | `true` |
| `MODEL_RATE_LIMITED` | 모델 요청이 일시적으로 제한되었습니다. | `true` |
| `MODEL_UNAVAILABLE` | 모델 서비스에 일시적으로 연결할 수 없습니다. | `true` |
| `MODEL_AUTH_FAILED` | 모델 서비스 인증 설정을 확인해 주세요. | `false` |
| `MODEL_CONFIGURATION_ERROR` | 모델 서비스 설정을 확인해 주세요. | `false` |
| `EVIDENCE_SCOPE_VIOLATION` | 답변을 생성하지 못했습니다. 잠시 후 다시 시도해 주세요. | `false` |
| `RAG_STREAM_FAILED` | 답변을 생성하지 못했습니다. 잠시 후 다시 시도해 주세요. | `true` |

Spring은 `retryable`을 사용자에게 그대로 노출할지는 공개 API 정책에서 결정한다. 내부 exception 이름, provider
response, secret은 SSE data에 포함하지 않는다.

## 7. Stream 시작 전 HTTP 오류

SSE header를 보내기 전에 발견한 오류는 JSON HTTP response로 반환한다.

| HTTP | 조건 | Response body | 재시도 |
|---:|---|---|---|
| `400` | JSON field·타입·제약 위반, unknown field | `{"detail":"invalid RAG request"}` | 같은 요청으로 금지 |
| `401` | Bearer 없음·형식 오류·서명/claim/만료 오류 | `{"detail":"invalid internal credentials"}` | 새 token 없이 금지 |
| `406` | `Accept`에 `text/event-stream` 없음 | `{"detail":"Accept must include text/event-stream"}` | header 수정 후 가능 |
| `409` | active/recent `requestId` 재사용 | `{"detail":"requestId was already used"}` | 새 `requestId` 필요 |
| `503` | 인증기 미배선 | `{"detail":"internal authentication is not configured"}` | 배포 설정 수정 필요 |
| `503` | RAG service 미배선 | `{"detail":"RAG service is not configured"}` | 배포 설정 수정 필요 |
| `503` | process-local active 요청 한도 초과 | `{"detail":"too many active RAG requests"}` | 일시 지연 후 새 요청 가능 |

`401`에는 `WWW-Authenticate: Bearer`가 포함된다. 이 endpoint의 body validation 오류는 FastAPI 기본 `422`가
아니라 `400`으로 정규화한다.

SSE `200`을 시작한 뒤에는 HTTP status를 바꾸지 않고 `answer.error` terminal event를 사용한다.

## 8. 중복, 재시도와 취소

### 8.1 `requestId`

- `requestId`는 응답 재생을 제공하는 idempotency key가 아니다.
- 현재 Python registry는 process-local이며 active와 bounded recent ID를 기억한다.
- 같은 process에 같은 ID를 다시 보내면 이전 stream 종료 여부와 관계없이 `409`일 수 있다.
- multi-replica 전체 중복 방지는 제공하지 않는다.

### 8.2 재시도

명시적 재시도는 항상 다음을 새로 만든다.

```text
새 requestId + 새 60초 JWT + 같은 사용자 질문
```

- `400`, `401`, `406`, `409`는 자동 retry하지 않는다.
- `answer.insufficient`는 retry하지 않는다.
- `answer.error.retryable=true` 또는 stream 시작 전 일시적 연결 실패만 제한적으로 retry할 수 있다.
- SSE resume과 `Last-Event-ID`는 지원하지 않는다.
- 일부 delta를 받은 뒤 재시도하면 UI는 이전 partial text를 버리고 새 stream으로 교체한다.

### 8.3 취소

브라우저가 연결을 닫으면 Spring은 AI response body subscription을 취소한다. `ai-api`는 retrieval/model iterator에
취소를 전파하고 request lease를 해제한다. 취소 시 terminal event가 없을 수 있다.

## 9. Timeout과 buffering

현재 Python 기본 timeout은 다음과 같다.

| 구간 | 기본값 |
|---|---:|
| retrieval 전체 | 5초 |
| model stream 전체 | 60초 |

Spring HTTP client는 다음 조건을 만족해야 한다.

- 연결 timeout과 전체 stream timeout을 구분한다.
- 정상 model stream이 60초까지 걸릴 수 있으므로 짧은 일반 REST read timeout을 적용하지 않는다.
- response를 메모리에 전부 모으지 않고 streaming body로 소비한다.
- reverse proxy buffering을 끄고 `Cache-Control: no-cache, no-transform`을 유지한다.
- SSE heartbeat가 없다는 점을 고려한다.

구체적인 Spring connection pool·timeout 숫자는 Java 운영 설정이며 이 wire 계약에 포함하지 않는다.

## 10. 관측성과 로그

양측은 최소 다음 값을 구조화 로그에 남길 수 있다.

| 값 | 로그 허용 |
|---|---:|
| `requestId` | O |
| `lessonId`·`sessionId` | O |
| HTTP status·SSE terminal code | O |
| 처리 시간·retry 여부 | O |
| JWT 원문·signature·shared secret | **금지** |
| 사용자 질문 전문 | 기본 금지 |
| GMS/BGE provider response 전문 | 금지 |

Spring trace ID와 `requestId`를 함께 남기면 Browser→Spring→AI 호출을 연결할 수 있다. 별도 trace header는 v0.1
계약에 추가하지 않는다.

## 11. 구현 체크리스트

### 11.1 Spring 담당

- [ ] 사용자 인증·수강·lesson/session 관계를 AI 호출 전에 검증한다.
- [ ] `AI_API_BASE_URL`, `AI_INTERNAL_JWT_SECRET`을 외부 설정으로 받는다.
- [ ] `HS256`으로 정확한 5개 claim과 60초 TTL token을 발급한다.
- [ ] 새 `requestId`를 만들고 camelCase body를 보낸다.
- [ ] `Accept: text/event-stream`과 Bearer header를 보낸다.
- [ ] SSE frame을 buffer 없이 읽고 공개 stream으로 중계한다.
- [ ] client disconnect를 AI upstream cancellation으로 전파한다.
- [ ] 동일 `requestId` 자동 retry를 하지 않는다.
- [ ] token과 secret을 로그에 남기지 않는다.

### 11.2 RAG/AI 담당

- [ ] `AI_INTERNAL_JWT_SECRET` 미설정 시 fail closed `503`으로 유지한다.
- [ ] `HS256`만 allowlist하고 5개 필수 claim과 시간을 검증한다.
- [ ] 인증 실패를 모두 동일한 `401`로 정규화한다.
- [ ] 인증 성공 뒤에만 body·Accept를 검증하고 RAG adapter를 호출한다.
- [ ] request·source scope와 terminal event 불변식을 유지한다.
- [ ] 모든 failure에서 JWT·provider secret을 정제한다.
- [ ] runtime entrypoint에 실제 인증기를 배선한다.

## 12. 최소 계약 테스트

### 12.1 Python

| 분류 | 필수 사례 |
|---|---|
| 정상 | 유효한 HS256 JWT + 정상 body → SSE `200` |
| 형식 | Authorization 없음·Basic·잘못된 Bearer → `401` |
| 서명 | 다른 secret·손상 token·`alg=none`·다른 alg → `401` |
| claim | 잘못되거나 누락된 `iss`, `aud`, `scope`, `iat`, `exp` → `401` |
| 시간 | 만료, 미래 `iat`, 60초 초과 수명 → `401` |
| 설정 | secret·인증기 미배선 → `503` |
| 안전 | 모든 인증 실패에서 retriever/model 호출 0회 |
| 요청 | invalid body `400`, Accept 누락 `406`, 중복 ID `409` |
| stream | delta 순서, terminal 정확히 1개, citation union, cancellation |

테스트는 고정 JWT 문자열을 저장하지 않고 test secret과 현재 또는 frozen clock으로 token을 생성한다.

### 12.2 Spring

| 분류 | 필수 사례 |
|---|---|
| token | `alg=HS256`, 5개 claim, TTL 60초 |
| request | URL·header·camelCase body 정확성 |
| stream | delta 순서 보존과 terminal parsing |
| cancel | downstream disconnect 시 upstream 취소 |
| 오류 | `401/409/503`과 `answer.error` 처리 |

### 12.3 로컬 E2E 완료 기준

1. Spring과 Python에 같은 test secret을 주입한다.
2. Spring의 인증된 사용자 요청 한 건이 Python 내부 endpoint에 도달한다.
3. Python이 JWT를 검증하고 SSE `200`을 시작한다.
4. Spring이 delta와 terminal event를 순서대로 중계한다.
5. 다른 secret으로 서명한 token은 `401`이고 RAG model 호출은 0회다.
6. 양쪽 로그 어디에도 JWT와 secret이 나타나지 않는다.

## 13. v0.1에서 하지 않는 것

| 항목 | 후속 도입 조건 |
|---|---|
| `RS256`·PEM key pair | 운영에서 발급/검증 trust domain을 분리할 때 |
| JWKS·`kid` rotation | 여러 key의 무중단 교체가 필요할 때 |
| `jti` replay registry | token 탈취 위협과 재연결 정책을 함께 확정할 때 |
| JWT resource ID binding | 내부 network 밖으로 경계가 확장될 때 |
| request body hash | 질문 변조까지 서명할 명확한 요구가 생길 때 |
| multi-replica request registry | `ai-api`를 2개 이상 운영할 때 |
| SSE resume·응답 replay | 사용자 재연결 UX와 저장 비용을 합의할 때 |
| VOD 통합 시간축 | attempt-local 좌표를 session-relative 좌표로 승격할 때 |

## 14. 리뷰 후 확정 절차

Spring·RAG 담당자는 아래 항목에 합의한다.

- [ ] 내부 URL과 Docker network 이름
- [ ] `HS256`과 secret 주입 방식
- [ ] issuer·audience·scope 고정값
- [ ] TTL 60초와 clock skew 5초
- [ ] request body 5개 field와 `contextTimeMs` 좌표
- [ ] SSE event·source union·error code
- [ ] 새 `requestId` 재시도와 cancellation 정책

합의 후 이 문서의 상태를 `Accepted`로 바꾸고 루트 `CONTRACT.md`에 정본 링크와 요약을 추가한다. 계약을 바꾸면
Spring·Python 양측 계약 테스트를 같은 변경에서 갱신한다.

## 참고

- [RFC 7519 — JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519.html)
- [RFC 8725 — JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html)
