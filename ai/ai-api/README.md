# ai-api

EC2에서 실행하는 Spring 전용 FastAPI 서비스다. E1의 프로세스 생존성·설정 경계와 E5의
라이브 자막 rolling context를 제공한다. RAG/SSE 업무 API는 E6에서 구현한다.

```bash
cd ai/ai-api
uv sync --frozen
AI_API_INTERNAL_TOKEN=<32자 이상 내부 토큰> uv run python -m app.main
```

- `GET /healthz`: 프로세스 생존
- `GET /readyz`: application lifespan 준비 상태
- `GET /metrics`: 자막 consumer lag/pending, 오류 및 메모리 context 지표
- 기본 주소: `127.0.0.1:8010`

운영에서는 내부 토큰과 설정을 secret/environment로 주입하고 브라우저에 직접 노출하지 않는다.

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
