# realtime-agent (ai/)

LiveKit 서버에서 오디오 트랙만 구독해서 받은 프레임을 로컬 STT로 전달하는 FastAPI 프로젝트.
`docs/ARCHITECTURE.md`·[ADR-0011](../docs/decisions/songjeongki/0011-ai-three-services.md)의 3개 AI 서비스 중
**realtime-agent** 역할이다. FastAPI + raw `livekit`/`livekit-api` SDK를 쓰는 이유는
[ADR-0021](../docs/decisions/박진우/0021-realtime-agent-fastapi-raw-sdk.md) 참고.

## 범위

- 포함: LiveKit 룸 접속(subscribe-only) → 오디오 트랙만 구독 → 프레임을 STT 인터페이스로 전달.
- **제외(다음 작업)**: 실제 로컬 STT 모델 통합(`app/stt/stub.py`는 배선 검증용 스텁, 진짜 STT 아님),
  Redis Streams로 자막(`caption.partial|final|revised`, CONTRACT.md §3-3) 발행, 오디오 리샘플링/포맷 변환
  (모델이 정해져야 요구 샘플레이트가 확정됨).

## 실행

```bash
cd ai
uv sync
cp .env.example .env   # 값 채우기 (LIVEKIT_API_KEY/SECRET 등)
uv run uvicorn app.main:app --reload --port 8001
```

`uv`가 없다면: `pip install uv` 또는 https://docs.astral.sh/uv/getting-started/installation/

## 로컬 검증 (infra/livekit + av-bot 픽스처 사용)

1. `infra/livekit/` 에서 `docker compose up -d` 로 로컬 LiveKit(+Redis+Egress+MinIO+av-bot) 기동.
   `av-bot`은 룸 `stt-test`에 참가자 `av-bot`으로 오디오/영상을 상시 퍼블리시하는 테스트 픽스처.
2. `ai/.env`: `LIVEKIT_URL=ws://localhost:7880`, `LIVEKIT_API_KEY`/`LIVEKIT_API_SECRET`은
   `infra/livekit/CREDENTIALS.txt`와 동일 값, `STT_ROOM=stt-test`.
3. 서버 기동 후 `GET http://localhost:8001/healthz` → `{"status": "ok"}`.
4. 몇 초 후 `GET http://localhost:8001/readyz` → `connected: true`, `receivingAudio: true`.
5. 앱 로그에 `stt.stub frame#...` 라인이 주기적으로 찍히면 구독→STT 핸드오프가 동작하는 것.

## 환경변수

`.env.example` 참고. `AGENT_TARGET_IDENTITY`를 비워두면 방의 모든 참가자 오디오를 구독하고,
값을 채우면 그 identity(예: 강사)의 오디오만 구독한다.

## 포트

기본 `8001`. 8080(Spring)·8083(Vite dev)과 겹치지 않게 고른 값 — 다른 Python 서비스(ai-api 등)가
추가되면 이 표를 갱신할 것.

## 열린 항목

- 실제 로컬 STT 모델 선택/통합 — 별도 ADR 대상(`docs/decisions/songjeongki/0013-unified-streaming-stt.md` "bake-off" 참고).
- 오디오 리샘플링/포맷 변환 — 모델 확정 후 결정.
- Redis Streams로 caption 발행(CONTRACT.md §3-3) — 다음 작업. POLICY.md 기준 이 메시지 스키마는 계약 테스트 대상.
