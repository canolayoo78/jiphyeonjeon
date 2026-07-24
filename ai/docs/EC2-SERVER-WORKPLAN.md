# EC2 Python AI 작업·완료 설계서

> 기능 정본: [`docs/ai`](../../docs/ai/README.md) · 공유 계약: [`docs/CONTRACT.md`](../../docs/CONTRACT.md) · 서버 간 계약: [SERVER-INTEGRATION-CONTRACT.md](SERVER-INTEGRATION-CONTRACT.md)

## 1. 목적과 작업 경계

이 문서는 GPU STT 서버가 아닌 **EC2에서 실행할 Python AI 서비스**의 구현 순서와 완료 기준을
정한다. EC2에는 Spring과 미디어 인프라뿐 아니라 CP3의 `ai-api`, `ai-worker`와 이들이 사용하는
RabbitMQ·MinIO/S3·PostgreSQL/pgvector·앱 Redis가 함께 있다.

### 이 작업의 소유 범위

- `ai-api`: Spring 내부 요청을 받는 FastAPI RAG/SSE 서비스
- `ai-worker`: RabbitMQ 작업을 소비하는 PPTX ingestion 서비스
- `contracts`: Java/Python이 함께 검증할 payload schema와 fixture
- PostgreSQL `ai` 스키마와 pgvector 기반 검색 데이터
- `ai-rag-live` Redis consumer group과 세션별 bounded 최근 자막 문맥
- Python 서비스 공통 설정, 내부 인증, 로깅, metric, health/readiness, graceful shutdown
- EC2용 Dockerfile/Compose와 DB·Redis·RabbitMQ·MinIO 연결

### 인접 팀 소유 범위

| 범위 | 소유자 | EC2 Python의 연동 동작 |
|---|---|---|
| LiveKit 오디오 구독·STT·자막 발행 | GPU `realtime-agent` | GPU가 발행한 `ai:captions:live`를 `ai-rag-live` group으로 소비 |
| 권한·세션·강의·공식 게시 데이터 | Spring | Spring이 검증한 내부 요청만 받고 `core` 스키마는 수정하지 않음 |
| Agent dispatch·callback 수신·FE 자막 전달 | Spring | 공유 fixture를 제공하고 Spring 경계와 통합 검증 |
| 영상·녹화·room 종료 | LiveKit/Egress + Spring | 장애를 코어 종료로 전파하지 않고 AI 처리 상태만 보고 |

Spring `backend/`와 GPU `ai/realtime-agent/` 구현은 명시적인 공동 작업 요청 없이 수정하지 않는다.
Python은 `core` 스키마를 직접 쓰지 않고 자체 `ai` 스키마만 소유한다.

## 2. 목표 파일 구조

```text
ai/
├─ ai-api/
│  ├─ app/
│  │  ├─ api/                 # internal HTTP와 SSE adapter
│  │  ├─ application/         # 질문 처리 use case
│  │  ├─ retrieval/           # 자료·최근 자막 검색 port
│  │  ├─ adapters/            # PostgreSQL, Redis, LLM client
│  │  └─ main.py              # 조립만 담당
│  ├─ tests/
│  ├─ pyproject.toml
│  └─ Dockerfile
├─ ai-worker/
│  ├─ app/
│  │  ├─ consumers/           # RabbitMQ envelope 수신
│  │  ├─ ingestion/           # PPTX parse·chunk·embedding use case
│  │  ├─ adapters/            # MinIO/S3, pgvector, callback
│  │  └─ main.py              # worker 조립만 담당
│  ├─ tests/
│  ├─ pyproject.toml
│  └─ Dockerfile
├─ contracts/
│  ├─ schemas/                # JSON Schema 또는 동등한 공유 형식
│  └─ fixtures/               # Java/Python 공통 정상·실패 payload
├─ realtime-agent/            # GPU 담당, 이번 구현 범위 아님
├─ docs/
└─ .env.example               # 실제 secret 금지
```

서비스끼리 다른 서비스의 `app` 패키지를 import하지 않는다. 공유 가능한 것은 계약 fixture와 작은
기술 중립 유틸리티뿐이며, application 규칙을 `common` 패키지에 숨기지 않는다.

## 3. EC2 내부 파이프라인

### 3.1 PPTX 등록·재색인·삭제

```text
Spring: MinIO/S3 업로드 완료
→ RabbitMQ MATERIAL_INDEX
→ ai-worker: envelope와 jobId 멱등 검증
→ objectKey로 PPTX 다운로드
→ PPTX가 직접 제공하는 텍스트·표·발표자 노트 추출
→ chunk 생성과 embedding
→ PostgreSQL ai 스키마에 새 content version 저장
→ 전체 성공 뒤 active version 원자적 전환
→ Spring 서명 HTTP callback으로 성공/실패 보고
```

- 같은 `jobId` 재전달은 중복 처리하지 않는다.
- 같은 `materialId` 재등록은 기존 active version을 처리 중간에 지우지 않는다.
- 실패한 새 version은 검색 대상이 되지 않는다.
- `MATERIAL_DELETE`는 `inputRef` 원본 객체와 해당 material에서 파생된 모든 AI index를 멱등 삭제한다.
- 저장된 version보다 낮은 delete는 stale로 거부하며, 더 높은 version의 후속 index는 재등록으로 허용한다.
- 이미지 OCR·vision, 임의 PDF 변환, 직접 업로드 UI는 MVP에서 제외한다.

### 3.2 실시간 자막의 RAG 문맥 소비

```text
GPU realtime-agent
→ XADD ai:captions:live caption.delta
→ ai-api 측 ai-rag-live consumer group
→ sessionId별 bounded rolling context
→ 질문 시 contextTimeMs 이전 최근 문맥 검색
```

- Spring의 `spring-live`와 Python의 `ai-rag-live`는 반드시 다른 consumer group이다.
- `delta`의 선행 공백과 문장부호를 변경하지 않는다.
- 장기 자막 원본의 권위는 Spring 저장본이며 Python 메모리는 짧은 검색 문맥만 유지한다.
- rolling window, backlog, retention 수치는 운영 측정 전 provisional 설정으로 둔다.

### 3.3 근거 기반 Q&A SSE

```text
Spring: 인증·수강 권한·lesson/session 범위 검증
→ POST /internal/v1/rag/answers:stream
→ ai-api: S2S 인증과 requestId 검증
→ 질문 시점의 active material version 검색
→ contextTimeMs 이전 최근 자막 문맥 검색
→ 근거 충분성 판정
→ LLM streaming
→ answer.delta 반복
→ answer.done + PPTX slide/자막 시간 citation
```

- 브라우저는 `ai-api`를 직접 호출하지 않는다.
- 자료는 라이브 중 변경되지 않는다는 MVP 전제를 사용한다.
- 근거가 부족하면 추측 답변 대신 `insufficient` 또는 정해진 오류 event로 종료한다.
- client disconnect 시 진행 중 retrieval/LLM 작업을 취소한다.
- 질문·답변 본문은 MVP에서 영속 저장하지 않고 model run과 제한된 trace만 남긴다.

## 4. 현재 구현 수준

| 항목 | 상태 | 근거·다음 완료 조건 |
|---|---|---|
| GPU `realtime-agent` | 다른 담당자 부분 구현 | EC2에서는 수정하지 않고 통합 fixture만 사용 |
| `ai-api` | 기반 구현 | 독립 entrypoint와 health/readiness 완료, RAG/SSE는 E6에서 구현 |
| `ai-worker` | E4 완료 | RabbitMQ consumer·PPTX pipeline과 실제 인프라 통합 검증 완료 |
| `contracts` | 위치 확정 | 책임·경계 문서 완료, Java/Python fixture와 schema는 E2에서 구현 |
| PostgreSQL `ai` 스키마 | E3 완료 | Alembic migration, BGE-M3 vector(1024), shadow version 전환·권한 통합 테스트 |
| PPTX ingestion | E4 완료 | 실제 RabbitMQ·MinIO·PostgreSQL + 계약 호환 test embedder로 등록·삭제·retry/DLQ 검증 |
| BGE-M3 로컬 CUDA smoke | 완료 | RTX 4050에서 실제 모델 17 chunks·1024d unit norm·peak 2185.1 MiB 검증 |
| BGE-M3 원격 GPU runtime 연동 | 로컬 구현 | 인증 HTTP runtime·ai-api adapter 구현. EC2/GPU 서버 배포 증거 필요 |
| 최근 자막 context consumer | E5 완료 | 독립 consumer group, session 격리·bounded context, 실제 Redis 재시작 복구 검증 |
| RAG Q&A SSE | E6 로컬 조립 | SSE·검색·GMS·BGE adapter 조립과 단위 경계 완료. 실제 GMS smoke·공유 registry·Spring E2E 필요 |
| 용어 기능 | 보류 | CP3 indexing/Q&A 안정화 후 범위 재결정 |
| 정제 자막 | 보류 | 실시간 자막과 분리해 2주차 이후 재검토 |

레거시 `ai/app`과 `ai/RAG`를 제거한 것은 위 기능의 구현 완료를 뜻하지 않는다. CP3 서비스는 현재
계약을 기준으로 새로 구현한다.

## 5. 커밋 단위 실행 계획

각 단계는 앞 단계의 완료 게이트를 통과한 뒤 진행한다. 빈 handler나 사용하지 않는 queue를 만들어
완료처럼 보이게 하지 않는다.

### E1. EC2 Python workspace와 서비스 생존성

권장 커밋: `feat: EC2 AI 서비스 실행 골격 구성`

- [x] `ai-api`, `ai-worker`, `contracts` 디렉터리와 실행 서비스별 독립 dependency lock을 만든다.
- [x] `ai-api`의 `/healthz`, `/readyz`와 종료 동작을 구현한다.
- [x] `ai-worker`의 process startup, signal shutdown과 관리용 `/healthz`·`/readyz`를 구현한다.
- [x] 환경변수 누락 시 운영 진입점이 fail-fast하도록 한다.
- [x] 구조화 로그에 `service`, `event`, `correlation_id`, `duration_ms`, `error_code`를 통일한다.
- [x] unit test와 Ruff가 두 서비스에서 독립적으로 통과한다.

완료 증거: 두 프로세스의 기동·정상 종료 로그, health/readiness 응답, 설정 실패 테스트.

worker 관리 HTTP는 기본 `127.0.0.1:8011`이며 업무 API가 아니다. 컨테이너 probe가 pod/container
주소로 접근해야 할 때만 host를 `0.0.0.0`으로 바꾸고 외부 ingress에는 노출하지 않는다. E4에서는
`/readyz`가 RabbitMQ 연결과 consumer 준비 상태까지 함께 판정하도록 확장한다.

### E2. 공유 계약과 테스트 fixture

권장 커밋: `test: Java Python AI 연동 계약 고정`

- [x] `MATERIAL_INDEX`, `MATERIAL_DELETE` envelope를 고정한다.
- [x] ingestion 결과 callback의 정상·실패 fixture와 HMAC 원문을 고정한다.
- [x] Q&A request와 `answer.delta|done|insufficient|error` SSE fixture를 고정한다.
- [x] `caption.delta`, `caption.stream.completed` Redis fixture를 참조한다.
- [x] camelCase, contract version, ID·길이 제한과 오류 payload를 검증한다.
- [x] 계약을 변경하면 `docs/CONTRACT.md`와 Spring 측 fixture 변경 필요성을 명시한다.

완료 증거: Python contract test와 Spring 담당자가 그대로 사용할 fixture 경로.

### E3. PostgreSQL `ai` 스키마와 storage adapter

권장 커밋: `feat: RAG 인덱스 저장 구조 구성`

- [x] pgvector extension과 `ai` schema migration을 만든다.
- [x] document/material version, chunk, embedding, ingestion job, model run을 정의한다.
- [x] active version은 하나만 검색되도록 DB 제약과 원자적 전환을 구현한다.
- [x] Python runtime role이 `core` schema에 쓰지 못하는 경계를 테스트한다.
- [x] 실제 PostgreSQL 기반 repository 통합 테스트를 작성한다.

완료 증거: migration 적용 결과, 재적용 안전성, version 전환·rollback 테스트.

### E4. PPTX ingestion worker

권장 커밋: `feat: PPTX 자료 인덱싱 worker 구현`

- [x] RabbitMQ consumer, manual ACK, retry와 DLQ 정책을 구현한다.
- [x] MinIO/S3 object adapter와 크기·확장자·MIME 제한을 구현한다.
- [x] PPTX 텍스트·표·발표자 노트를 deterministic하게 추출한다.
- [x] chunk와 embedding을 생성하고 새 version에 저장한다.
- [x] 전체 성공 후 active version을 교체한다.
- [x] `jobId` 중복, 같은 material 재색인, 삭제, poison message를 검증한다.
- [x] Spring 결과 callback은 저장 commit 이후 호출하며 실패 상태를 구조화한다.

완료 증거: 실제 RabbitMQ·MinIO·PostgreSQL 통합 테스트와 고정 최소 PPTX fixture.

2026-07-24 E4 인프라 검증에서 사용자 제공 PPTX를 원문 출력 없이
`17 pages / 87 blocks / 17 chunks`로 처리했다. 이 E2E는 BGE-M3 계약과 같은 `1024`차원 unit
vector를 반환하는 결정적 test embedder를 사용해 INDEX·중복 INDEX·DELETE·중복 DELETE, poison
DLQ, missing object의 5초 지연 3회 retry와 DLQ를 실제 컨테이너로 통과했다.

실제 BGE-M3는 별도 CUDA smoke에서 RTX 4050, `torch 2.13.0+cu130`으로 같은 PPTX의 17 chunks를
임베딩해 1024차원 unit norm과 peak allocated 2185.1 MiB를 확인했다. 이 smoke는 DB·MinIO lifecycle
E2E나 운영 GPU의 STT 동시 수용량 증거가 아니다. 인증 HTTP runtime과 ai-api adapter는 이후 로컬
경로에 구현했지만 운영 EC2→GPU 배포 검증은 아직 없다.

### E5. 실시간 자막 rolling context

권장 커밋: `feat: 실시간 자막 RAG 문맥 소비`

- [x] `ai-rag-live` consumer group으로 `ai:captions:live`를 읽는다.
- [x] `sessionId`별 bounded context와 `contextTimeMs` 범위 검색을 구현한다.
- [x] 다른 session의 delta가 섞이지 않도록 격리한다.
- [x] 공백·문장부호, 중복 event, sequence gap, completed를 처리한다.
- [x] Redis 장애와 consumer 재시작 시 코어 기능을 막지 않는다.
- [x] lag, pending, dropped context를 metric으로 노출한다.

완료 증거: 실제 Redis에서 `spring-live`와 독립적으로 같은 entry를 소비하는 통합 테스트.

2026-07-24 E5 검증에서 격리 Redis DB의 같은 entry를 `spring-live`와 `ai-rag-live`가 각각
소비·ACK했고, 동일 consumer 이름으로 재시작했을 때 미ACK PEL을 먼저 복구해 context를 재구성했다.
인메모리 context의 단일 replica·재시작 경계와 복구 정책은 canola ADR-0024에 기록했다.

### E6. 근거 기반 Q&A SSE

권장 커밋: `feat: 근거 기반 RAG 답변 스트리밍`

- [x] Spring 전용 S2S 인증과 lesson/session scope를 검증한다.
- [x] active PPTX version과 최근 자막 context를 함께 검색한다.
- [x] deterministic fake로 retrieval과 SSE 계약을 먼저 테스트한다.
- [x] `answer.delta`, `answer.done`, `answer.error`를 순서대로 발행한다.
- [x] PPTX page와 caption time range citation을 반환한다.
- [x] 근거 부족, DB/LLM timeout, 잘못된 scope, client disconnect를 검증한다.
- [x] cross-lesson/session data leakage 테스트를 필수로 둔다.
- [x] GMS OpenAI-compatible 실제 LLM streaming adapter와 `ai/.env` secret 경계를 구현한다.
- [x] 인증 BGE-M3 질문 임베딩을 조립하고 embedding/LLM client 종료를 lifespan에 등록해 `run()`을 연다.
- [ ] process 간 공유 `requestId` registry와 Spring proxy E2E를 검증한다.

공동 통합 완료 증거: Java 팀이 구현한 Spring proxy와 공유 fixture를 사용한 end-to-end SSE 로그.

Java 인계 경계: 현재 AI 작업은 `CONTRACT.md §3-6`, JSON Schema·fixture, ai-api 내부 endpoint만
제공하고 `backend/` 구현은 수정하지 않는다. Java 팀은 이 계약으로 HTTP + SSE client/proxy를 자체
구현한다. 호출 헤더·선행 HTTP 상태와 SSE terminal event는 `docs/ai/AI-BACKEND-INTEGRATION.md §3-3`에
정리했다.

2026-07-24 Python 코어는 UUID request/citation, S2S bearer, active-version pgvector 검색, E5 자막
문맥 조합, deterministic SSE와 timeout·취소·누출 방어 테스트까지 구현했다. GMS LLM adapter는
`AsyncOpenAI` 비동기 stream, 고정 gateway, provider 오류 정규화와 취소 시 close까지 구현했다.
인증 BGE runtime·질문 adapter와 PostgreSQL retrieval을 로컬 `run()`에 조립했으며 빈 DB smoke의
정상 terminal event는 `answer.insufficient`다. 공유 request registry와 EC2/GPU 배포, Spring proxy
연결 증거는 아직 없으므로 E6의 공동 통합 완료는 선언하지 않는다.

### E7. EC2 배포와 운영 통합

권장 커밋: `chore: EC2 AI 서비스 배포 구성`

> 2026-07-24 범위 조정: EC2 image를 억지로 운영 완료 처리하지 않고,
> [canola ADR-0028](../../docs/decisions/canola/0028-prioritize-local-ai-container-images.md)에 따라
> `ai-api`, 인증 `bge-runtime`, CUDA extra를 포함한 `ai-worker:local-cuda` image의 로컬 재현을 먼저
> 검증한다. 6GB GPU에서는 `rag`와 `ingest` profile을 상호배타적으로 실행하며, 이 checkpoint는 아래
> EC2 운영 완료 체크를 닫지 않는다.

- [ ] `ai-api`와 `ai-worker` Docker image를 독립적으로 만든다.
- [ ] RabbitMQ, PostgreSQL/pgvector, MinIO/S3, 앱 Redis 연결을 배포 설정에 주입한다.
- [ ] internal API는 공인망에 노출하지 않고 Spring만 허용한다.
- [ ] timeout, connection pool, retry/DLQ, graceful shutdown을 실제 컨테이너에서 검증한다.
- [ ] 공유 context 저장소 도입 전까지 `ai-api` replica를 1로 강제하고 배포 manifest를 검사한다.
- [ ] 종료 grace 이후 강제 종료까지 포함해 멈춘 consumer가 컨테이너 종료를 막지 않는지 검증한다.
- [ ] secret이 image, Git, 로그에 포함되지 않는지 검사한다.
- [ ] metric과 readiness를 운영 수집기에 연결한다.

완료 증거: EC2 container 상태, readiness, queue/DB/Redis 연결, secret scan 결과.

### E8. GPU·Spring 포함 통합 검증

권장 커밋: `docs: EC2 AI 통합 검증 결과 기록`

- [ ] GPU 자막이 앱 Redis에 들어오고 `ai-rag-live`가 같은 session 문맥을 만든다.
- [ ] Spring 질문이 `ai-api` SSE를 거쳐 citation 포함 답변으로 돌아온다.
- [ ] PPTX 등록 후 worker 처리 완료 전에는 구 version, 완료 후에는 새 version만 검색된다.
- [ ] AI API·worker·Redis·RabbitMQ 중 하나가 실패해도 영상·채팅·자료 원본은 유지된다.
- [ ] `correlationId`, `jobId`, `requestId`, `sessionId`, `materialId`로 전체 로그가 연결된다.

## 6. 공통 TDD 규칙

변경 순서는 `실패하는 계약/동작 테스트 → 최소 구현 → 리팩터링 → 실제 의존성 통합 smoke`다.

| 경계 | 필수 테스트 |
|---|---|
| HTTP/SSE | 인증, 필드, 상태, event 순서, 취소, timeout |
| RabbitMQ | manual ACK, 중복, retry, DLQ, poison message |
| PostgreSQL | migration, transaction rollback, active version, scope 격리 |
| Redis | consumer group 분리, 공백 보존, 중복, gap, session 격리 |
| MinIO/S3 | object 없음, 크기/MIME 제한, 다운로드 중 실패 |
| 모델 adapter | deterministic fake 계약 후 실제 모델 smoke |

외부 의존성을 전부 mock한 테스트만으로 완료하지 않는다. PostgreSQL·Redis·RabbitMQ·MinIO는 최소 한
경로에서 실제 컨테이너 통합 테스트를 통과해야 한다.

## 7. 로깅과 관측성

공통 필드는 snake_case로 통일한다.

```text
service, event, correlation_id, request_id, job_id, worker_id, session_id,
lesson_id, material_id, content_version, redis_entry_id,
duration_ms, retry_count, error_code
```

- 질문 원문, 전체 자막, PPTX 원문은 기본 INFO 로그에 남기지 않는다.
- API key, JWT, callback signature, Redis/RabbitMQ password는 어떤 level에도 남기지 않는다.
- 정상 중복은 INFO 또는 metric으로 처리하고 stack trace를 반복하지 않는다.
- DLQ 이동, cross-scope 거부, active version 전환 실패, consumer lag는 WARN/ERROR와 metric을 함께 남긴다.
- model ID/revision, prompt version, embedding version은 결과 재현에 필요한 범위로 기록한다.

## 8. 보류·후속 범위

- Markdown 정제 자막: 실시간 자막과 분리, 2주차 이후 재검토
- 전문용어 후보·설명: indexing/Q&A 안정화 후 범위 확정
- 이미지 OCR·표 이미지 해석·Vision ROI: MVP 이후
- reranker와 score threshold 최적화: 고정 평가셋 확보 후
- 질문·답변 영속 보존: 개인정보·보존 정책 확정 후
- 자료의 라이브 중 변경: MVP에서는 금지, 후속 version pinning 설계
- STT provider·GPU 공유 runtime·동시 room 용량: GPU 담당 범위

## 9. 완료 보고 형식

각 커밋 완료 보고에는 다음을 남긴다.

- 커밋 ID와 변경한 실행 단위
- Ruff·unit/contract/integration test 결과와 개수
- 사용한 실제 dependency와 container 상태
- 적용 migration/version
- 대표 `jobId`·`requestId`·Redis entry 또는 SSE 종료 event
- 완료하지 않은 항목과 다음 커밋 한 개

E5의 실시간 자막 rolling context는 독립 consumer group과 실제 Redis 복구 검증까지 완료했다. 다음 작업은
**E6: 근거 기반 Q&A SSE**이며 active PPTX와 최근 자막 context를 함께 검색한다.
