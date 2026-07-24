# LiveClass AI

`ai/`는 LiveClass의 실시간 음성 인식, 강의자료 인덱싱, 근거 기반 질의응답을 담당한다. 각 실행
서비스는 독립된 `pyproject.toml`과 `uv.lock`을 사용하며 다른 서비스의 Python package를 직접
import하지 않는다. 서비스 간 연동은 HTTP, Redis Stream, RabbitMQ, PostgreSQL을 통해서만 한다.

## 전체 디렉터리 구조

```text
ai/
├─ realtime-agent/   LiveKit 강사 음성을 STT 자막으로 변환하는 GPU 서비스
├─ bge-runtime/      BGE-M3 embedding을 제공하는 내부 GPU HTTP 서비스
├─ ai-api/           자막과 자료 근거를 조합해 답변을 SSE로 제공하는 FastAPI 서비스
├─ ai-worker/        PPTX 자료를 비동기로 파싱·청킹·인덱싱하는 RabbitMQ worker
├─ contracts/        Spring과 Python이 공유하는 JSON Schema와 검증 fixture
├─ docs/             서버 배치, 연동 경계, 마이그레이션 및 검증 작업 문서
├─ .env.example      로컬 AI 서비스 환경변수 예시
└─ README.md         AI 영역 전체 구조와 서비스 경계
```

`models/`, `.venv/`, `.uv-cache/`와 Hugging Face cache는 로컬 실행 자산이며 제품 소스가 아니다.
Git에 커밋하지 않는다.

## 서비스 책임

| 서비스 | 입력 | 주요 처리 | 출력 | 소유 데이터 |
|---|---|---|---|---|
| `realtime-agent` | LiveKit room job과 강사 microphone | 오디오 정규화, STT, 자막 event 생성 | Redis Stream 자막, Spring lifecycle callback | 영속 데이터 없음 |
| `bge-runtime` | 인증된 내부 HTTP text batch | BGE-M3 CUDA 추론과 응답 검증 | 1024차원 unit-normalized embedding | Hugging Face model cache |
| `ai-worker` | RabbitMQ material job | MinIO 다운로드, PPTX 파싱, 청킹, embedding, version 전환 | PostgreSQL `ai` schema, Spring 결과 callback | `ai` schema의 자료·chunk·embedding·job 기록 |
| `ai-api` | Spring의 내부 RAG HTTP 요청 | 질문 embedding, pgvector 검색, 자막 문맥 결합, GMS 답변 생성 | LiveClass SSE answer event | 현재 자막 context와 request registry는 process memory |

## 서비스 간 통신

```text
Spring
├─ LiveKit explicit dispatch
│    └─ realtime-agent
│         ├─ Redis Stream ai:captions:live ──→ ai-api
│         └─ signed lifecycle callback ─────→ Spring
├─ RabbitMQ material job
│    └─ ai-worker
│         ├─ MinIO에서 PPTX 읽기
│         ├─ PostgreSQL ai schema에 index 저장
│         └─ signed result callback ────────→ Spring
└─ POST /internal/v1/rag/answers:stream
     └─ ai-api
          ├─ HTTP ──→ bge-runtime
          ├─ SQL ───→ PostgreSQL/pgvector
          ├─ memory ← Redis 자막 consumer 결과
          └─ HTTPS ─→ GMS OpenAI-compatible API
```

Spring은 사용자 인증, 수강 권한, `lessonId`와 `sessionId`의 관계, 공개 API를 소유한다. Python
서비스는 Spring이 검증한 내부 요청을 처리하되, 검색 결과가 요청 lesson/session 범위를 벗어나지
않는지 다시 검사한다. 브라우저는 Python 내부 서비스에 직접 접근하지 않는다.

## PostgreSQL 소유권

- Spring/Flyway는 `core` schema를 소유한다.
- Python/Alembic은 `ai` schema와 `alembic_version`을 소유한다.
- `ai-worker`가 자료 version, chunk, embedding과 job 상태를 기록한다.
- `ai-api`는 `SET LOCAL ROLE ai_app`을 사용해 active 자료를 읽기만 한다.
- Python runtime 계정은 `core` schema를 변경하지 않는다.

## 로컬 Docker 실행

공통 인프라와 Java는 `docker-compose.yml`, 선택적인 AI 서비스는
`docker-compose.ai.local.yml`에 있다. 두 파일을 같은 Compose 명령에 전달하므로 동일 network와
PostgreSQL, Redis, RabbitMQ, MinIO를 사용한다.

RTX 4050 6GB에서는 `bge-runtime`과 CUDA `ai-worker`가 BGE-M3를 각각 적재하므로 `rag`와
`ingest` profile을 동시에 장시간 실행하지 않는다. 구체적인 명령은 루트
[`RUN.md`](../RUN.md#방법-c-로컬-ai-docker-선택)를 따른다.

## 현재 상태와 다음 단계

로컬 RTX 4050에서 `bge-runtime`의 CUDA 인식, 실제 BGE-M3 1024차원 embedding, 인증 HTTP 호출을
검증했다. `ai-api`는 이 runtime을 사용해 RAG production wiring을 조립한다.

브랜치 병합 이후 필요한 작업은 다음과 같다.

1. `bge-runtime` 이미지를 GPU 서버에 배포한다.
2. GPU 서버의 사설 주소, 방화벽 allowlist, TLS 또는 내부망 정책과 secret 주입 방식을 확정한다.
3. EC2 `ai-api`의 `AI_API_EMBEDDING_BASE_URL`을 GPU 서버 주소로 변경하고 timeout·장애 처리를 검증한다.
4. `ai-worker`용 remote embedding adapter를 구현해 로컬 `BgeM3EmbeddingModel`을 대체한다.
5. GPU 서버에서 STT와 BGE runtime을 동시에 실행해 VRAM, 첫 자막 지연, embedding 처리량을 측정한다.
6. Spring → `ai-api` SSE, Spring → RabbitMQ → worker → callback의 실제 서버 E2E를 수행한다.
7. `ai-api`를 여러 replica로 확장하기 전에 자막 context와 request registry를 공유 저장소로 이전한다.

서버별 완료 조건과 작업 증거는 [`docs/README.md`](docs/README.md)를 기준으로 관리한다.
