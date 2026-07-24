# ai/AGENTS.md — Python AI 서비스 보충 규칙

> 정본은 루트 [`AGENTS.md`](../AGENTS.md). 이 파일은 `ai/` 작업 시 함께 적용되는 얇은 어댑터다.

- 제품 스택: Python 3.12, `uv`, `realtime-agent`(LiveKit), `bge-runtime`(FastAPI/CUDA),
  `ai-api`(FastAPI), `ai-worker`(RabbitMQ). 각 서비스는 자체 `pyproject.toml`과 `uv.lock`을 사용한다.
- 실행과 검증 명령은 각 서비스 README를 따른다. 명령은 해당 서비스 디렉터리에서 실행한다.
- 린트: `uv run ruff check app tests`
- realtime-agent의 현재 아키텍처 근거는 [canola ADR-0009](../docs/decisions/canola/0009-livekit-agents-room-job-runtime.md),
  [ADR-0015](../docs/decisions/canola/0015-ai-mvp-scope-and-status-contracts.md),
  [ADR-0020](../docs/decisions/canola/0020-stt-only-gpu-node.md),
  [ADR-0025](../docs/decisions/canola/0025-bge-m3-gpu-inference-placement.md),
  [ADR-0029](../docs/decisions/canola/0029-bge-runtime-internal-http-contract.md)다. 과거 raw SDK PoC의
  [ADR-0021](../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md)은 대체된 기록이다.
- 범위와 담당 경계는 [docs/README.md](docs/README.md)와 각 서비스 README를 확인한다.
