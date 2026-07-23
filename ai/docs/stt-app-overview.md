# STT 앱(realtime-agent) 한눈에 보기

> **주의: 이전 `ai/app` PoC 기준 문서다.** 현재 서버 분리와 구현 구조는
> [AI 서버 분리 작업 가이드](README.md) 및 `ai/realtime-agent` 코드를 우선한다.

> 이 문서는 `ai/` 폴더의 STT 앱이 **무엇을 하는 프로그램인지, 어떻게 동작하는지**를
> 처음 보는 사람도 이해할 수 있게 정리한 설명서다. 규칙/계약의 정본은
> [`AGENTS.md`](../AGENTS.md)이고, 이 문서는 그걸 대체하지 않는다.

## 한 줄 요약

**화상 수업(LiveKit) 중 강사의 목소리를 실시간으로 듣고, 텍스트 자막으로 바꿔서
Redis에 계속 쌓아주는 프로그램.** 유튜브 자동 자막과 비슷한 걸 실시간으로 한다고
생각하면 된다.

## 전체 그림

```
[강사 마이크]
     │  (LiveKit 화상 수업 서버로 오디오 전송)
     ▼
┌─────────────────────────────────────────────────────────┐
│                    이 STT 앱 (ai/)                        │
│                                                           │
│  1. LiveKit 접속      → 강사 오디오 트랙만 구독            │
│  2. 발화 구간 자르기   → 침묵/음성 구간을 감지(VAD)         │
│  3. 음성 → 텍스트      → Nemotron 모델로 실시간 전사        │
│  4. 문장 다듬기        → 마침표 기준으로 줄바꿈             │
│  5. Redis에 저장       → 나중에 누구나 조회 가능하게         │
└─────────────────────────────────────────────────────────┘
     │
     ▼
[Redis Stream: stt:{room}]  ← 여기 쌓인 자막을 monitor 페이지나 다른 서비스가 읽어감
```

## 단계별로 뭘 하는 앱인가

### 1. LiveKit 룸에 "듣기 전용"으로 접속
- 파일: `app/livekit_client/connector.py`
- 이 앱은 화상 수업방(LiveKit room)에 **오디오를 보내지 않고 받기만** 하는 특수한
  참가자로 들어간다. 마치 회의에 마이크/카메라 없이 "청취 전용"으로 들어가는 것과 같다.
- 방에 이미 강사가 말하고 있어도, 나중에 이 앱이 접속하면 놓치지 않고 트랙을 찾아서
  구독한다.
- `AGENT_TARGET_IDENTITY` 설정값을 비워두면 방의 **모든 사람**의 목소리를, 값을
  채우면 **그 사람(예: 강사)만** 구독한다.

### 2. 오디오 프레임을 받아서 STT로 넘기기
- 파일: `app/livekit_client/audio_stream.py`
- LiveKit에서 오디오는 아주 잘게 쪼개진 조각(프레임) 단위로 계속 흘러들어온다.
  이 프레임을 하나씩 받아서 다음 단계(STT 엔진)로 그대로 전달하는 파이프 역할만 한다.

### 3. "언제부터 언제까지가 한 문장(발화)인가" 자르기 — VAD
- 파일: `app/stt/vad_segmenter.py`
- 사람 목소리는 끊김 없이 계속 오지만, 자막은 "문장 단위"로 나와야 자연스럽다.
  그래서 **침묵 구간(무음)이 일정 시간 이상 지속되면 거기서 한 발화가 끝난 것으로
  본다** (VAD = Voice Activity Detection, 음성 구간 감지).
- 너무 짧게 자르면 단어 중간이 끊기고, 너무 길게 두면 자막이 안 나오니 최소/최대
  길이 제한도 있다 (기본: 최소 1초, 최대 8초, 무음 0.5초 지속 시 종료).
- 말이 8초를 넘어가면 강제로 자르되, 끊기는 부분을 살짝 겹쳐서 문맥이 완전히
  끊기지 않게 한다.

### 4. 음성 → 텍스트 변환 — Nemotron ASR
- 파일: `app/stt/nemotron_asr.py`
- NVIDIA의 `nemotron-3.5-asr-streaming-0.6b`라는 음성인식 모델을 로컬에서 돌려서
  잘라낸 음성 구간을 텍스트로 바꾼다.
- **스트리밍 방식**이라 한 문장이 다 끝나야 텍스트가 나오는 게 아니라, 모델이
  인식하는 대로 **글자/단어 조각이 실시간으로 조금씩 나온다** (자막이 타이핑되듯
  늘어나는 이유).

### 5. 문장 다듬기 + 발행 준비
- 파일: `app/stt/nemotron.py` (전체 파이프라인을 조립하는 핵심 파일)
- 모델이 내놓는 텍스트 조각을 이어붙이고, 마침표(`.!?`) 기준으로 줄을 나눠서
  읽기 좋은 형태로 만든다.
- 같은 발화 안에서는 "아직 말하는 중"(`is_final=false`)으로 여러 번 발행하다가,
  발화가 끝나면 마지막에 "확정됨"(`is_final=true`)으로 한 번 더 발행한다.

### 6. Redis에 저장
- 파일: `app/stt/redis_publisher.py`
- 완성/진행 중인 자막 텍스트를 **Redis Stream**(로그처럼 순서대로 쌓이는 자료구조)에
  계속 추가(`XADD`)한다. 키 이름은 `stt:{room}` (예: `stt:stt-test`).
- 왜 Redis를 쓰나: 이 앱(자막을 만드는 쪽)과, 그 자막을 실제로 보여줘야 하는 다른
  서비스(웹 화면, Spring 서버 등)가 서로 다른 프로세스이기 때문에, 중간에 결과를
  임시로 쌓아두는 저장소가 필요하다. Redis Stream은 "누가 몇 번째 자막부터 봤는지"를
  기억하며 순서대로 읽기에 적합해서 선택됐다.

### 7. 실시간 모니터 페이지 (개발/디버깅용)
- 파일: `app/monitor.py`
- 브라우저에서 `http://localhost:8001/`로 접속하면, Redis에 쌓인 자막을 300ms마다
  가져와서 화면에 실시간으로 보여주는 간단한 뷰어다. 실제 서비스 화면이 아니라
  "지금 STT가 제대로 되고 있나" 눈으로 확인하기 위한 개발용 페이지.

### 8. 헬스체크
- 파일: `app/main.py`
- `/healthz`: 서버 자체가 살아있는지만 확인.
- `/readyz`: LiveKit에 접속돼 있고, 최근에도 오디오 프레임을 실제로 받고 있는지
  확인 (다른 서비스가 "이 STT 서비스 준비됐나?" 물어볼 때 쓰는 용도).

## 파일 지도 (빠른 참조)

| 파일 | 역할 (한 줄) |
|---|---|
| `app/main.py` | 앱 시작/종료, 헬스체크 엔드포인트 |
| `app/config.py` | `.env` 값 읽어서 설정 객체로 |
| `app/monitor.py` | 브라우저용 실시간 자막 확인 페이지 |
| `app/livekit_client/connector.py` | LiveKit 룸 접속 + 오디오 트랙 구독 |
| `app/livekit_client/audio_stream.py` | 트랙 → 프레임 → STT로 전달 |
| `app/stt/vad_segmenter.py` | 오디오를 "발화 구간"으로 자르기 |
| `app/stt/nemotron_asr.py` | 음성 → 텍스트 (모델 추론) |
| `app/stt/nemotron.py` | 위 조각들을 이어붙여 최종 조립 + Redis 발행 |
| `app/stt/redis_publisher.py` | Redis Stream에 자막 쓰기 |

## 실행 방법 (요약)

```bash
cd ai
uv sync
cp .env.example .env   # LIVEKIT_URL, API_KEY/SECRET 등 채우기
uv run uvicorn app.main:app --reload --port 8001
```

로컬 테스트용 LiveKit 서버 + 가짜 오디오 참가자(`av-bot`)가 필요하면
`infra/livekit/`에서 `docker compose up -d`. 자세한 절차는 [`README.md`](../README.md) 참고.

## 지금 상태에서 알아둘 점 (아직 다 안 끝남)

- Redis에 쓰는 필드 이름(`seq`/`revision` 등)이 Spring 쪽 정식 계약
  (`CONTRACT.md` §3-3, `sessionId`/`lessonId`/`segmentId`)과 아직 다르다 — 연동 전에
  맞춰야 함.
- `/readyz`를 Spring이 아직 실제로 호출하도록 연동돼 있지 않다.
- 실제 LiveKit 서버 + 실제 음성으로 "진짜 전사가 되는지"까지는 이 환경에서
  검증되지 않았다 (헬스체크/설정 로딩까지만 확인됨).

더 자세한 튜닝 포인트는 [`local-model-tuning-points.md`](local-model-tuning-points.md),
LiveKit API 세부사항은 [`livekit-stt-api-notes.md`](livekit-stt-api-notes.md) 참고.
