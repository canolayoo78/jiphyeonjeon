# ai-api

EC2에서 실행하는 Spring 전용 FastAPI 서비스다. E1에서는 프로세스 생존성과 설정 경계만 제공하며
RAG/SSE 업무 API는 E6에서 구현한다.

```bash
cd ai/ai-api
uv sync --frozen
AI_API_INTERNAL_TOKEN=<32자 이상 내부 토큰> uv run python -m app.main
```

- `GET /healthz`: 프로세스 생존
- `GET /readyz`: application lifespan 준비 상태
- 기본 주소: `127.0.0.1:8010`

운영에서는 내부 토큰과 설정을 secret/environment로 주입하고 브라우저에 직접 노출하지 않는다.
