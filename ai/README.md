# LiveClass AI

AI 서비스의 현재 제품 구현은 [`realtime-agent`](realtime-agent/README.md)다. LiveKit room job에서
강사 오디오를 구독하고 교체 가능한 STT provider로 처리한 뒤 앱 Redis에 실시간 자막을 발행한다.

## 디렉터리

```text
ai/
├─ realtime-agent/  # CP2 실시간 STT 제품 코드
├─ RAG/             # 구형 RAG PoC; 제품 실행 경로 아님
└─ docs/            # 서버 분리·마이그레이션 작업 문서
```

`ai-api`, `ai-worker`, `contracts`, `experiments`는 후속 CP에서 추가할 목표 구조이며 아직 미구현이다.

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
