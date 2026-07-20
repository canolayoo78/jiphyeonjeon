# ai/AGENTS.md — realtime-agent 전용 보충 규칙

> 정본은 루트 [`AGENTS.md`](../AGENTS.md). 이 파일은 `ai/` 작업 시 함께 적용되는 얇은 어댑터다.

- 스택: Python 3.12, FastAPI, `uv` (pyproject.toml + uv.lock).
- 실행: `uv sync && uv run uvicorn app.main:app --reload --port 8001` (상세: [README.md](README.md)).
- 린트: `uv run ruff check .`
- 이 서비스의 아키텍처 근거는 [ADR-0021](../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md).
- 범위 경계(스텁 vs 실제 구현)는 [README.md](README.md) "범위"/"열린 항목" 참고 — 완료 보고 시 이 경계를 벗어나지 않았는지 확인.
