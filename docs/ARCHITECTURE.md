# LiveClass AI — 아키텍처 (확정판)

> 📍 하네스 개요: [harness/README.md](harness/README.md) · 정본 규칙: [../AGENTS.md](../AGENTS.md) · 로드맵: [CP-ROADMAP.md](CP-ROADMAP.md)
>
> LiveClass AI의 **확정 아키텍처 기준선**. 결정 근거는 [decisions/](decisions/) ADR, 세부 계약은 [CONTRACT.md](CONTRACT.md)에 둔다. 결정 변경 시 이 문서와 해당 ADR을 함께 갱신한다.

## 제품 한 줄
**실시간 라이브 강의 플랫폼** — 강사가 WebRTC로 라이브 강의, 실시간 **자막·용어·자료 근거 RAG** 제공. 지난 강의는 **녹화 다시보기**(지평선 넘어 교정된 자막·용어·RAG 전체 제공). **영상 업로드는 없음**(콘텐츠는 전부 라이브+녹화); 자료 PPTX만 업로드.

> 기존 SSAFY PJT 명세·스켈레톤은 **참고용**, 본 기획으로 제로베이스 재설계([decisions/songjeongki/0003](decisions/songjeongki/0003-greenfield-redesign.md)). **완전 라이브 지향** — 업로드 강의 미지원, VOD는 라이브 녹화(Egress)에서만 나온다([decisions/songjeongki/0010](decisions/songjeongki/0010-self-host-vod.md)). RAG류는 구조 우선·고도화는 별도.

## 확정 스택

| 컴포넌트 | 스택 | 근거 ADR |
|---|---|---|
| Front-end | **React 19 + TypeScript** (FE/BE 분리, TanStack Query, SSE/WS) | [0002](decisions/songjeongki/0002-react-typescript-frontend.md) |
| 컨트롤/데이터 | **Spring Boot 4.1 + Java 21**(virtual threads), JPA, Security | [0006](decisions/songjeongki/0006-backend-spring-plus-python-ai.md)·[0009](decisions/songjeongki/0009-java21-spring-boot-3.md) |
| 인증 | **HttpOnly 쿠키 + Redis 세션**(엣지) · 내부 S2S=단명 JWT · 미디어=LiveKit JWT | [0014](decisions/songjeongki/0014-auth-redis-session-cookie.md) |
| AI (3서비스) | **realtime-agent(LiveKit, 라이브 STT)** + **ai-api(FastAPI, RAG SSE)** + **ai-worker(RabbitMQ, chunk·embed·후보)** | [0011](decisions/songjeongki/0011-ai-three-services.md) |
| DB | **PostgreSQL + pgvector** (core/ai 스키마 분리) | [0005](decisions/songjeongki/0005-db-postgres-pgvector.md) |
| 캐시·fast path | **Redis** (cache/session/rate-limit + STT·라이브 자막 Streams) | [0008](decisions/songjeongki/0008-ai-bus-redis-streams-session-clock.md)·[0012](decisions/songjeongki/0012-hybrid-queue.md) |
| 잡 큐 | **RabbitMQ** (ingestion: PPTX 파싱·chunk·embed·후보·2-pass 교정) | [0012](decisions/songjeongki/0012-hybrid-queue.md) |
| 미디어 | **LiveKit self-host(SFU) + Egress(녹화→HLS) + MinIO + nginx** | [0004](decisions/songjeongki/0004-media-livekit-selfhost.md)·[0010](decisions/songjeongki/0010-self-host-vod.md) |
| LLM | 외부 API → model gateway(추후 로컬) | — |

- BGE-M3 GPU runtime은 `ai-api`·`ai-worker`의 내부 inference adapter이며 네 번째 제품 서비스로
  계산하지 않는다.
- 배포: **EC2 애플리케이션/미디어 노드**(Spring·LiveKit/Egress·Redis·`ai-api`·`ai-worker`) +
  **별도 GPU 노드**(`realtime-agent` STT + BGE-M3 inference runtime). GPU 노드는 EC2의 LiveKit에
  agent로 등록해 자막을 발행하며, EC2 Python 서비스에는 embedding inference만 제공한다. 근거:
  [canola ADR-0020](decisions/canola/0020-stt-only-gpu-node.md)·[ADR-0025](decisions/canola/0025-bge-m3-gpu-inference-placement.md).
- `ai-api`·`ai-worker` 자체는 GPU 서버에 올리지 않는다. FE dev 8083 / Spring 8080.

## 핵심 원칙 (플레인 분리)
1. **React는 Spring으로만** 업무·AI 요청. Python AI는 외부 비노출(권한·정책·비용을 Spring이 검증).
2. **Spring(core) / Python(ai) 스키마 공동수정 금지** — 한 클러스터, 스키마·계정 분리.
3. **긴 작업은 RabbitMQ 잡**, HTTP 요청에서 처리 안 함. Redis는 durable 큐로 쓰지 않음(cache/session/fast-path만).
4. **미디어 바이트는 Spring/Python을 통과하지 않음** — 라이브는 WebRTC로 LiveKit 직접, 다시보기 HLS는 nginx 직접. (영상 업로드 없음; 자료 PPTX만 업로드)
5. **AI 결과는 후보** — 자막·용어·노트·퀴즈는 원본(ai) 보존 + 강사 수정·게시본(core) 분리.
6. **AI 장애가 코어(라이브 영상·채팅·수강·다시보기)를 막지 않음**(degraded). LiveKit/Egress 미디어 경로는 AI와 격리.

## 컴포넌트 다이어그램

```mermaid
flowchart LR
  FE["React (TS)<br/>LiveKit client · HLS.js(다시보기) · SSE/WS"]
  subgraph EC2["EC2 애플리케이션·미디어 노드"]
    SP["core-api<br/>인증·강좌·수강·퀴즈·채팅·정책<br/>LiveKit 토큰·Egress 제어·AI 게이트웨이·outbox"]
    PG[("PostgreSQL + pgvector<br/>core / ai 스키마")]
    RD[("Redis<br/>cache·session·STT/라이브 Streams")]
    MQ[["RabbitMQ<br/>ingestion 배치(chunk·embed·후보)"]]
    LK["LiveKit SFU (라이브)"]
    EG["Egress (녹화→HLS)"]
    OBJ[("MinIO")]
    NGX["nginx (HLS 서빙·재생토큰 게이트)"]
    API["ai-api (CP3 이후)"]
    WK["ai-worker (CP3 이후)"]
  end
  subgraph GPU["GPU 서버 — AI inference"]
    AG["realtime-agent<br/>LiveKit agent + VAD + STT"]
    MODEL["로컬 STT 모델/runtime"]
    EMB["BGE-M3 inference runtime<br/>1024d unit norm"]
  end
  GW["외부 LLM gateway<br/>(CP3 이후)"]

  FE -- "REST/SSE/WS" --> SP
  FE -- "WebRTC (라이브)" --> LK
  FE -- "HLS (다시보기)" --> NGX
  SP -- "토큰/Egress 제어" --> LK
  SP --- PG
  SP --- RD
  SP -- "잡 발행" --> MQ
  SP -- "internal(권한·정책)" --> API
  MQ --> WK
  SP -- "CreateDispatch" --> LK
  LK -- "agent job + 강사 오디오<br/>(사설망/TLS)" --> AG
  AG --> MODEL
  AG -- "caption XADD + lease<br/>(사설망/TLS)" --> RD
  AG -. "상태 callback<br/>(internal HTTPS)" .-> SP
  RD -- "consume" --> SP
  LK -- "녹화" --> EG
  EG --> OBJ
  NGX --> OBJ
  API --> PG
  API --> GW
  API -. "질문 embedding<br/>(사설망, CP3)" .-> EMB
  WK --> PG
  WK -. "문서 embedding<br/>(사설망, CP3)" .-> EMB
```

### 배포 네트워크 경계

| 출발 | 도착 | 용도 | 노출 원칙 |
|---|---|---|---|
| Spring(EC2) | LiveKit(EC2) | 토큰·Egress·명시 dispatch 제어 | EC2 내부 주소 우선 |
| GPU `realtime-agent` | LiveKit(EC2) | agent 등록, job 수신, room 오디오 구독 | 사설망/VPN 또는 TLS endpoint |
| GPU `realtime-agent` | 앱 Redis(EC2) | session lease, `caption.*` Streams 발행 | **6379 인터넷 공개 금지**, 보안그룹에서 GPU만 허용 |
| GPU `realtime-agent` | Spring(EC2) | 준비·실행·종료 상태 callback | internal HTTPS + 서명 검증 |
| EC2 `ai-worker`·`ai-api` | GPU BGE runtime | 문서·질문 embedding 추론 | 사설망, 인증, bounded request·timeout; 외부 공개 금지 |

Spring이 GPU 프로세스를 직접 기동하거나 오디오를 중계하지 않는다. Spring은 LiveKit에 dispatch를
만들고, 이미 실행 중인 GPU `realtime-agent`가 LiveKit에서 job과 오디오를 받아 처리한다. BGE
runtime은 EC2 Python의 내부 inference 대상이며 RabbitMQ·MinIO·DB·Spring credential을 갖지 않는다.
EC2의 **앱 Redis**와 LiveKit/Egress용 Redis는 논리·인증·용도를 분리한다([canola ADR-0006](decisions/canola/0006-separate-app-and-livekit-redis.md)).

## 데이터플로우

### 1) 라이브 강의 (실시간 자막) — 코어
```mermaid
sequenceDiagram
  actor T as 강사
  actor S as 학생
  participant SP as Spring
  participant LK as LiveKit(+Egress)
  participant AG as realtime-agent
  participant RD as Redis Streams
  T->>SP: 수업 시작
  SP->>LK: 토큰 발급 + Egress(녹화) 시작
  SP->>LK: CreateDispatch(room, agentName, metadata)
  LK->>AG: available agent server에 room job 할당
  AG->>LK: job 수락 + room 연결
  T->>LK: 오디오/영상 (WebRTC)
  S->>LK: 구독 (WebRTC)
  LK->>AG: 강사 오디오 (방당 1회)
  AG->>AG: 스트리밍 STT (partial/final, VAD)
  AG->>RD: caption 스트림
  RD->>SP: consume → 영속 + WS
  SP-->>S: WS 자막 (지평선 뒤 교정+용어+근거)
  T->>SP: 수업 종료
  SP->>LK: Egress 종료 처리 + DeleteRoom
  LK-->>AG: room disconnected
  AG->>AG: STT buffer flush + 자원 정리
  LK-->>SP: room_finished / egress_ended webhook(보조)
  Note over LK,SP: 격리 — AI 죽어도 영상·채팅 유지
```

라이브 시작·종료의 업무 권위, agent 배정과 webhook 역할은 [canola ADR-0011](decisions/canola/0011-live-agent-dispatch-lifecycle.md)을 따른다. webhook은 상태 확인·재조정용이며 코어 종료의 유일한 조건이 아니다.

### 2) RAG 질문 (현재 강의 맥락)
```mermaid
sequenceDiagram
  actor S as 학생(FE)
  participant SP as Spring
  participant API as ai-api(FastAPI)
  participant EMB as BGE runtime(GPU)
  participant PG as pgvector
  participant GW as LLM Gateway
  S->>SP: 질문 + lessonId + 현재시각 + difficulty
  SP->>SP: 인증·수강·AI정책·비용한도
  SP->>API: internal (검증된 scope)
  API->>EMB: 질문 embedding (internal)
  EMB-->>API: 1024d unit-norm vector
  API->>PG: FTS + vector, scope filter, RRF
  PG-->>API: 근거 후보(자료·자막)
  API->>GW: 프롬프트 + 근거
  GW-->>API: 구조화 답변 + citation
  API-->>SP: SSE(토큰 스트림)
  SP-->>S: SSE 중계 (근거 없으면 INSUFFICIENT_EVIDENCE)
```

### 3) RAG ingestion (라이브 자막 + 자료 → 후보)
```mermaid
flowchart LR
  ST["라이브 STT transcript(ai)"] --> CH["chunk"]
  M["강사 PPTX 업로드"] --> MP["ai-worker: PPTX 파싱"]
  MP --> CH
  CH --> EMB["BGE runtime(GPU)"]
  EMB --> EM["vector → pgvector"]
  EM --> CAND["용어·노트·퀴즈 후보(ai)"]
  CAND --> REV["강사 수정·게시 → core(published_transcript·glossary_term…)"]
```
- 잡은 **idempotency + outbox**로 유실·중복 방지, 실패는 **DLQ**. STT는 라이브 스트리밍(VAD, overlap → 전문용어 recall).

### 4) 녹화 → 다시보기 (지평선 넘음 = 전체 기능)
```mermaid
flowchart LR
  L["라이브 세션(실시간 자막·용어·RAG 생성)"] --> EG["LiveKit Egress: 녹화 → HLS → MinIO"]
  L --> DB["자막·용어·근거·요약 영속(core/ai)"]
  EG --> RP["다시보기: HLS 재생(nginx)"]
  DB --> RP
  RP --> DONE["교정 자막·용어 호버·저장 컨텍스트 Q&A 전부 제공"]
```
- 다시보기는 **라이브 때 만든 산출물을 그대로 재생** — 지평선 뒤라 교정 완료본. 세션 상대 ms 좌표로 HLS·자막 자동 정렬.

## 도메인 모델 (core / ai 스키마)
근거: [decisions/songjeongki/0007](decisions/songjeongki/0007-domain-live-session.md)·[0005](decisions/songjeongki/0005-db-postgres-pgvector.md)

**`core` (Spring 쓰기, 공식)**: `user`(role enum) · `course`→`curriculum_section`→`lesson` · `live_session`(lesson의 라이브 인스턴스) · `video_asset`(Egress 녹화 HLS)·`material_asset`(PPTX) · `enrollment`·`learning_progress`·`bookmark` · `published_transcript`·`glossary_term` · `quiz`·`quiz_question`·`quiz_attempt` · `chat_message` · `outbox_events`

**`ai` (Python 쓰기, 후보/원본)**: `material_version`·`document_chunk`·`chunk_embedding`(RAG index) · `model_run`·`job_run`. 자막은 Spring이 원본을 저장하며, 용어·노트·퀴즈 후보는 해당 기능을 재채택할 때 추가한다.

- `lesson`은 **라이브로 진행**되고, 끝나면 그 **녹화(video_asset=Egress HLS)** 가 다시보기 소스. 영상 업로드 없음(자료 PPTX만).
- **2계층**: 원본(ai, 보존·RAG·타임스탬프) → 강사 수정 → 게시본(core, 학생 노출).
- **시간축**: 세션 상대 ms — 자막·HLS·다시보기 정렬.
- **보류**: org/멀티테넌트·roles테이블·audit_logs·learning_events·question_clusters.

## 다시보기 재생 인증 (defer + seam)
데모는 무인증 nginx 패스스루. 나중 드롭인용 seam 3개: ① 재생 URL은 Spring 발급(`GET /lessons/{id}/playback`) ② nginx를 처음부터 경로에 ③ `PlaybackTokenService` no-op. → 나중에 nginx secure_link/서명만 켜면 됨. [decisions/songjeongki/0010](decisions/songjeongki/0010-self-host-vod.md)

## 신뢰성 / 장애
- **outbox + idempotency + DLQ + correlation_id**(React→Spring→AI→Worker 추적).
- **degraded**: LLM/STT/embedding 장애 시 자막·보강만 중단, 코어(라이브 영상·채팅·다시보기) 유지. AI 전체 장애 시 Spring circuit open. **미디어 경로(LiveKit/Egress)는 AI와 무관하게 생존.**

## 데모 체크포인트 / 로드맵
증분 CP·착수 순서·의존성·역할은 [CP-ROADMAP.md](CP-ROADMAP.md). 라이브가 토대라 **미니멀 라이브(화상+채팅)** 를 첫 데모로, 그 위에 자막→RAG→다시보기.

## 열린 항목 (구현 직전 상세)
- Spring↔RabbitMQ 잡 envelope·callback, Redis Streams STT 메시지 스키마 → [CONTRACT.md](CONTRACT.md)
- 세션시계 변환 기준(LiveKit 트랙 타임스탬프 → 세션 t)
- 한국어 STT 공급자 bake-off, BGE-M3 검색 품질과 RAG 평가 게이트(고도화)
- LiveKit·Egress·TURN·nginx self-host Docker Compose 구성
