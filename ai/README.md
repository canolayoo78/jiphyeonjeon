# LiveClass AI

AI 서비스의 현재 기능 구현은 [`realtime-agent`](realtime-agent/README.md)다. EC2의 `ai-api`와
`ai-worker`는 독립 실행·생존성 기반만 있으며 RAG와 ingestion 기능은 아직 구현 중이다.

## 디렉터리

```text
ai/
├─ realtime-agent/  # CP2 실시간 STT 제품 코드, GPU 배포
├─ ai-api/          # EC2 FastAPI 기반, RAG/SSE 미구현
├─ ai-worker/       # EC2 worker 기반, RabbitMQ ingestion 미구현
├─ contracts/       # 공유 schema/fixture 위치, E2에서 계약 추가
└─ docs/            # 서버 분리·마이그레이션 작업 문서
```

`experiments`는 후속 CP의 목표 구조이며 아직 없다. 구형 RAG PoC는 제거됐으며 CP3 기능은 현재
계약에 맞춰 새로 구현한다.

## 실행과 테스트

```bash
cd ai/realtime-agent
uv sync --frozen
uv run ruff check app tests
uv run pytest
uv run python -m app.main dev
```

환경변수는 상위 [`ai/.env.example`](.env.example)을 참고한다. 실제 secret은 Git에 추가하지 않는다.
상세 실행법과 provider별 의존성은 [`realtime-agent/README.md`](realtime-agent/README.md)를 따른다.

서버별 담당 범위는 [`docs/README.md`](docs/README.md), 전체 실행법은 루트 [`RUN.md`](../RUN.md)를
확인한다.
