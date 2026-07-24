# LiveClass AI

AI 제품 코드는 GPU의 [`realtime-agent`](realtime-agent/README.md), EC2의
[`ai-api`](ai-api/README.md)와 [`ai-worker`](ai-worker/README.md)로 분리한다. ai-worker의 PPTX
ingestion은 E4 실제 인프라 검증까지 완료했고, ai-api는 E5 자막 context와 E6 RAG/SSE Python 코어,
GMS 답변 adapter까지 구현했다. 원격 질문 임베딩과 production RAG 조립은 아직 남아 있다.

## 디렉터리

```text
ai/
├─ realtime-agent/  # CP2 실시간 STT 제품 코드, GPU 배포
├─ ai-api/          # EC2 FastAPI, 자막 context와 RAG/SSE 코어
├─ ai-worker/       # EC2 RabbitMQ PPTX ingestion worker
├─ contracts/       # Python↔Spring 공유 JSON Schema와 fixture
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
실행·테스트 명령은 각 서비스 README와 lockfile을 따른다.

서버별 담당 범위는 [`docs/README.md`](docs/README.md), 전체 실행법은 루트 [`RUN.md`](../RUN.md)를
확인한다.
