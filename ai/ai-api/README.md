# ai-api

EC2에서 실행하는 Spring 전용 FastAPI 서비스다. E1의 프로세스 생존성·설정 경계, E5의
라이브 자막 rolling context와 E6의 RAG/SSE 계약 코어를 제공한다.

## 디렉터리 구조

```text
ai-api/
├─ app/
│  ├─ main.py          FastAPI 생성, endpoint 등록, lifespan과 자원 종료
│  ├─ config.py        `AI_API_*` 환경변수 파싱과 제약 검증
│  ├─ wiring.py        Redis, PostgreSQL, BGE, GMS 구현체 조립
│  ├─ runtime.py       Redis caption consumer 시작·중지 관리
│  ├─ logging_config.py 구조화 logging 설정
│  ├─ api/
│  │  └─ rag.py        내부 Bearer 인증과 RAG SSE HTTP adapter
│  ├─ rag/
│  │  ├─ models.py     RAG 요청, 근거, SSE event 모델
│  │  ├─ ports.py      근거 검색과 답변 모델 port
│  │  ├─ retrieval.py  PPTX 검색 결과와 자막 문맥 결합
│  │  ├─ registry.py   단일 process requestId 중복·수용량 관리
│  │  ├─ service.py    검색, scope 검증, 답변 stream orchestration
│  │  └─ sse.py        내부 event를 SSE frame으로 직렬화
│  ├─ retrieval/
│  │  ├─ models.py     자료 검색 결과 모델
│  │  └─ service.py    질문 embedding과 active 자료 검색 조합
│  ├─ captions/
│  │  ├─ models.py     Redis 자막 event 파싱 모델
│  │  └─ store.py      session별 bounded rolling context
│  └─ adapters/
│     ├─ redis_caption_consumer.py       Redis Stream consumer group
│     ├─ remote_bge_m3_embedding.py      BGE runtime HTTP client
│     ├─ pgvector_material_retrieval.py  PostgreSQL hybrid 검색
│     └─ gms_openai_answer.py            GMS streaming 답변 client
├─ tests/               단위·계약·PostgreSQL/Redis opt-in 통합 테스트
├─ Dockerfile           CPU runtime image
├─ pyproject.toml
├─ uv.lock
└─ README.md
```

의존 방향은 HTTP adapter와 외부 adapter가 `rag` 및 `retrieval`의 port를 구현하는 형태다.
`rag/service.py`는 FastAPI, Redis, PostgreSQL, GMS SDK를 직접 알지 않는다. 외부 client 생성과
종료는 `wiring.py`와 FastAPI lifespan에서 관리한다.

## 통신과 데이터 소유권

| 대상 | 방식 | 방향 | 목적 |
|---|---|---|---|
| Spring | 내부 HTTP + SSE | Spring → ai-api | 인증·권한 검증이 끝난 RAG 질문 처리 |
| Redis | Redis Stream consumer group | Redis → ai-api | realtime-agent가 발행한 자막 문맥 수집 |
| bge-runtime | Bearer 인증 HTTP | ai-api → GPU runtime | 질문을 자료와 동일한 BGE-M3 vector로 변환 |
| PostgreSQL | async SQL, `SET LOCAL ROLE ai_app` | ai-api → DB | 요청 lesson의 `ACTIVE` 자료 chunk 읽기 |
| GMS | OpenAI-compatible HTTPS stream | ai-api → GMS | 선택된 근거만 사용한 답변 생성 |

`ai-api`는 자료 index를 쓰지 않는다. 자막 context와 request registry는 현재 process memory에만
있으며 process 재시작 시 복원되지 않는다. 이 때문에 현재 replica 수는 1로 제한한다.

```bash
cd ai/ai-api
uv sync --frozen
uv run python -m app.main
```

로컬 설정 정본은 `ai/.env`다. `ai/.env.example`을 복사한 뒤 최소한
`AI_API_INTERNAL_TOKEN`과 아래 GMS 키를 채운다. 프로세스 환경변수는 같은 이름의 파일 값을
덮어쓴다.

```env
AI_API_GMS_API_KEY=<발급받은 GMS 키>
AI_API_GMS_MODEL=gpt-4.1
```

GMS 키는 서버 전용 secret이며 브라우저, 로그, 커밋에 넣지 않는다. realtime-agent의 직접 OpenAI
STT에 쓰는 `OPENAI_API_KEY`와도 공유하지 않는다. 답변 adapter는 고정된 GMS OpenAI-compatible
base URL의 `/chat/completions`를 `AsyncOpenAI`, `stream=True`, SDK retry 0으로 호출한다. provider
stream은 내부에서 소비하고 외부에는 아래 LiveClass SSE 계약으로 다시 발행한다.

- `GET /healthz`: 프로세스 생존
- `GET /readyz`: application lifespan 준비 상태
- `GET /metrics`: 자막 consumer lag/pending, 오류 및 메모리 context 지표
- 기본 주소: `127.0.0.1:8010`

운영에서는 내부 토큰과 설정을 secret/environment로 주입하고 브라우저에 직접 노출하지 않는다.
현재 `/readyz`는 process와 application lifespan만 나타내며 PostgreSQL, Redis, BGE runtime, GMS의
종합 준비 상태를 보장하지 않는다. 운영 배포 전 dependency별 startup 검증과 degraded metric 기준을
확정해야 한다.

## 근거 기반 Q&A SSE (E6)

- 내부 endpoint: `POST /internal/v1/rag/answers:stream`
- 필수 header: `Authorization: Bearer <internalServiceToken>`, `Accept: text/event-stream`
- 요청의 `lessonId`와 PPTX citation의 `materialId`는 Java 도메인 정본과 같은 UUID다.
- active PPTX chunk는 요청 lesson UUID와 `ACTIVE` 상태를 SQL에서 제한하고 vector/FTS 순위를
  RRF로 결합한다. RRF는 정렬에만 사용하고, 근거 채택은 cosine similarity `0.25` 이상 또는
  lexical score 양수인 후보로 별도 제한한다. 이 절대 relevance 기준은 고정 평가셋으로 조정해야
  한다. 최근 자막은 요청
  `sessionId`와 `contextTimeMs`로만 조회하고, 조합 뒤에도 cross-lesson/session evidence를 다시
  검사한다.
- `lessonId ↔ sessionId` 관계와 수강 권한은 `core`를 소유한 Spring이 호출 전에 검증한다. 현재
  caption event에는 `lessonId`가 없으므로 ai-api는 이 관계를 추정하지 않고, PPTX의 lesson scope와
  caption의 session scope를 각각 강제한다.
- stream은 `answer.delta`를 0회 이상 보낸 뒤 `answer.done`, `answer.insufficient`,
  `answer.error` 중 정확히 하나로 끝난다. 검색과 모델 생성에는 각각 bounded timeout을 적용하며
  Spring 연결이 끊기면 진행 중인 async 작업을 취소한다.
- 현재 caption event에는 시작 시각이 없으므로 caption citation의 `startMs`는 선택된 첫 delta의
  `audioEndMs`, `endMs`는 마지막 delta의 `audioEndMs`다. 정확한 발화 시작점이 필요하면 E5
  caption 계약에 시작 시각을 추가해야 한다.

GMS OpenAI-compatible LLM streaming adapter, 인증된 BGE-M3 HTTP adapter와 PostgreSQL retrieval은
production `run()`에서 조립된다. 로컬 Compose의 빈 DB smoke는 `200 text/event-stream` 뒤
`answer.insufficient` terminal event를 기대한다. BGE runtime·DB·설정이 없거나 수용량을 초과한
`503`은 성공 기준이 아니다. EC2 배포 검증, Spring proxy E2E와 process 간 공유 `requestId`
registry가 남아 있어 E6 운영 연결 완료로 보지는 않는다. 기본 `InMemoryRequestRegistry`는
active/recent 요청만 막는 단일 replica용 bounded guard다.

## 라이브 자막 context (E5)

- Redis Stream `ai:captions:live`를 독립 consumer group `ai-rag-live`로 읽는다.
- consumer 이름은 `AI_API_INSTANCE_ID`로 고정하며 처리 성공 또는 영구적인 잘못된 이벤트를
  판별한 뒤에만 수동 ACK한다.
- `sessionId`별 문맥은 `audioEndMs` 기준으로 조회하며 delta의 원문 공백을 그대로 보존한다.
- Redis 연결이 끊겨도 HTTP health/readiness는 유지하고 consumer 지표만 degraded로 표시한다.
- 메모리 상한은 `AI_API_CAPTION_CONTEXT_MAX_EVENTS`,
  `AI_API_CAPTION_CONTEXT_MAX_BYTES`, `AI_API_CAPTION_CONTEXT_MAX_SESSIONS`로 제한한다. byte 상한은
  보관 중인 UTF-8 delta 원문 기준이며 dedupe 값은 고정 길이 digest로만 유지한다. 용량 때문에
  원문이 제거된 session은 조회 결과의 `truncated`와 `incomplete`로 구분한다.
- Redis 연결·읽기는 `AI_API_REDIS_CONNECT_TIMEOUT_SECONDS`,
  `AI_API_REDIS_SOCKET_TIMEOUT_SECONDS`로 상한을 둔다.

현재 context 저장소는 프로세스 메모리 기반이므로 **ai-api는 단일 replica로 실행한다.** 설정의
`AI_API_REPLICA_COUNT`도 `1`만 허용한다. 여러
replica가 같은 group을 공유하면 세션 이벤트가 분산되어 각 프로세스의 문맥이 불완전해진다.
재시작 시 같은 consumer 이름의 미ACK PEL은 먼저 복구하지만, 이미 ACK한 과거 문맥은 복원하지
않는다. 내부 context 조회 결과의 `generation_id`와 `known_session`으로 현재 프로세스가 해당 세션을
관측했는지 구분하고, 재시작 뒤 처음 관측한 sequence가 1보다 크면 incomplete로 표시한다. 공유
저장소 또는 별도 replay/checkpoint는 후속 확장 범위다. E7 배포에서도 replica 수를 1로
고정하고, 종료 grace 뒤 컨테이너 강제 종료까지 검증해야 한다.

실제 Redis consumer group 검증은 격리된 DB를 지정해 실행한다.

```bash
AI_API_TEST_REDIS_URL=redis://localhost:6379/15 uv run pytest -q tests/test_redis_caption_consumer.py
```

실제 PostgreSQL active-version/scope 검색 검증은 격리된 DB URL을 지정해 실행한다.

```bash
AI_API_TEST_DATABASE_URL=postgresql+asyncpg://... \
AI_API_ALLOW_DESTRUCTIVE_TEST_DB=1 \
uv run pytest -q tests/test_material_retrieval_postgres.py
```
