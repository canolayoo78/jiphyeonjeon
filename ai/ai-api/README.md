# ai-api

EC2에서 실행하는 Spring 전용 FastAPI 서비스다. E1의 프로세스 생존성·설정 경계, E5의
라이브 자막 rolling context와 E6의 RAG/SSE 계약 코어를 제공한다.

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

GMS OpenAI-compatible LLM streaming adapter와 `ai/.env` 설정 경로는 구현되어 있다. 다만 현재
production `run()`은 RAG service를 조립하지 않으므로 endpoint가 명시적으로 `503`을 반환한다.
사용자가 보류한 ADR-0025의 원격 BGE-M3 질문 임베딩 adapter와 공유 `requestId` registry를 구현해
전체 서비스를 조립하기 전까지는 E6 운영 연결 완료로 보지 않는다. deterministic model/retrieval
fake는 계약과 실패·취소 테스트에서만 사용하며, 기본 `InMemoryRequestRegistry`도 active/recent
요청만 막는 테스트·로컬용 bounded guard다.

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
