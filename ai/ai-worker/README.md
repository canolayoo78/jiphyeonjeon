# ai-worker

EC2에서 실행하는 durable AI 작업 프로세스다. E1에서는 lifecycle과 관리 probe만 제공하며 RabbitMQ
PPTX ingestion은 E4에서 구현한다.

```bash
cd ai/ai-worker
uv sync --frozen
AI_WORKER_INSTANCE_ID=worker-1 \
AI_WORKER_DATABASE_URL=postgresql+asyncpg://ai_user:secret@localhost:5432/liveclass \
AI_WORKER_EMBEDDING_REVISION=<PINNED_COMMIT_SHA> \
uv run python -m app.main
```

DB migration은 runtime보다 높은 DDL 권한 계정으로 실행한다.

```bash
AI_WORKER_INSTANCE_ID=migration \
AI_WORKER_DATABASE_URL=postgresql+asyncpg://migration_user:secret@localhost:5432/liveclass \
uv run alembic upgrade head
```

runtime DB login은 `ai_app` role을 부여받아야 하며 `core` schema에는 쓸 수 없어야 한다.
`AI_WORKER_EMBEDDING_REVISION`에는 이동하는 `main` 대신 실제 배포한 BGE-M3 commit hash를 넣는다.

통합 테스트는 이름이 `_test`로 끝나는 전용 DB에서만 실행한다.

```bash
AI_WORKER_TEST_DATABASE_URL=postgresql+asyncpg://.../liveclass_ai_test \
AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB=1 \
uv run pytest
```

전용 DB는 `_test`로 끝나고 `core`, `ai`, `alembic_version`이 모두 없는 빈 DB여야 한다. 테스트는
migration downgrade와 fixture schema 삭제를 수행하므로 공유 테스트 DB에는 이 opt-in을 사용하지 않는다.

관리 HTTP는 업무 API가 아니며 기본 `127.0.0.1:8011`에만 열린다.

- `GET /healthz`: 프로세스 생존
- `GET /readyz`: worker event loop 준비 상태

E4부터 readiness는 RabbitMQ 연결과 consumer 준비 상태도 함께 확인한다. 컨테이너 probe 때문에
`AI_WORKER_MANAGEMENT_HOST=0.0.0.0`을 사용하더라도 외부 ingress에는 포트를 노출하지 않는다.
