# ai/AGENTS.md — realtime-agent 전용 보충 규칙

> 정본은 루트 [`AGENTS.md`](../AGENTS.md). 이 파일은 `ai/` 작업 시 함께 적용되는 얇은 어댑터다.

- 현재 제품 스택: Python 3.12, `livekit-agents`, `uv` (`realtime-agent/pyproject.toml` + `uv.lock`).
- 실행: `cd realtime-agent && uv sync && uv run python -m app.main dev` (상세:
  [realtime-agent/README.md](realtime-agent/README.md)).
- 린트: `uv run ruff check .`
- realtime-agent의 현재 아키텍처 근거는 [canola ADR-0009](../docs/decisions/canola/0009-livekit-agents-room-job-runtime.md),
  [ADR-0015](../docs/decisions/canola/0015-ai-mvp-scope-and-status-contracts.md),
  [ADR-0020](../docs/decisions/canola/0020-stt-only-gpu-node.md)이다. 과거 raw SDK PoC의
  [ADR-0021](../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md)은 대체된 기록이다.
- 범위와 담당 경계는 [docs/README.md](docs/README.md)와
  [realtime-agent/README.md](realtime-agent/README.md)를 확인한다.
