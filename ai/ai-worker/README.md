# ai-worker

EC2에서 실행하는 durable AI 작업 프로세스다. RabbitMQ에서 material job을 받아 MinIO PPTX를
검증·파싱·청킹하고 embedding을 pgvector shadow version으로 저장한 뒤 Spring에 결과를 callback한다.
현재는 로컬 CUDA 검증을 위해 BGE-M3 adapter가 프로세스 안에서 실행된다. 운영 목표는 ADR-0025에
따라 EC2의 이 프로세스는 유지하고 embedding inference만 GPU runtime으로 원격 호출하는 구조다.

## 디렉터리 구조

```text
ai-worker/
├─ app/
│  ├─ main.py          worker와 관리 HTTP server 실행, signal·graceful shutdown
│  ├─ config.py        `AI_WORKER_*` 환경변수 검증
│  ├─ wiring.py        RabbitMQ, MinIO, embedding, DB, callback 구현체 조립
│  ├─ runtime.py       consumer 실행 상태와 cleanup 관리
│  ├─ management.py    `/healthz`, `/readyz` 관리 endpoint
│  ├─ domain/
│  │  ├─ material_job.py RabbitMQ material job domain 모델
│  │  ├─ index_models.py index 저장 domain 모델
│  │  └─ errors.py       업무 오류 분류
│  ├─ application/
│  │  └─ process_material_job.py INDEX·DELETE use case와 version 전환
│  ├─ ports/
│  │  └─ material_ingestion.py asset, embedding, repository port
│  ├─ consumers/
│  │  └─ material_job.py 메시지 검증, use case 호출, callback 처리
│  ├─ ingestion/
│  │  ├─ pptx_parser.py PPTX ZIP 안전성 검증과 slide text 추출
│  │  ├─ chunker.py     page 단위 deterministic chunk 분할
│  │  └─ models.py      parser·chunk 결과 모델
│  └─ adapters/
│     ├─ rabbitmq.py              durable topology, retry, DLQ, ACK
│     ├─ minio_asset_reader.py    PPTX object 다운로드와 크기 제한
│     ├─ bge_m3_embedding.py      현재 로컬 CUDA embedding 구현
│     ├─ pgvector_index.py        shadow version 저장·전환·삭제
│     └─ spring_result_callback.py 서명된 terminal 결과 callback
├─ migrations/
│  ├─ env.py
│  └─ versions/0001_rag_index_storage.py  Python 소유 `ai` schema
├─ tests/               단위·계약·실인프라 opt-in E2E
├─ alembic.ini
├─ Dockerfile           migration image와 local CUDA worker image
├─ pyproject.toml
├─ uv.lock
└─ README.md
```

domain과 application은 RabbitMQ, MinIO, SQLAlchemy, Spring HTTP를 직접 사용하지 않는다. 외부 기술은
port 뒤의 adapter가 담당하며 `wiring.py`에서만 구체 구현을 선택한다.

## 통신과 데이터 소유권

| 대상 | 방식 | 방향 | 목적 |
|---|---|---|---|
| Spring | RabbitMQ direct exchange | Spring → worker | `MATERIAL_INDEX`, `MATERIAL_DELETE` 작업 전달 |
| RabbitMQ | durable queue + retry queue + DLQ | 양방향 | 수동 ACK, 지연 retry, poison message 격리 |
| MinIO | S3-compatible API | worker → MinIO | message의 `inputRef` PPTX 읽기 및 delete 처리 |
| PostgreSQL | async SQL transaction | worker → DB | `ai` schema의 job, 자료 version, chunk, embedding 기록 |
| Spring | 서명된 내부 HTTP callback | worker → Spring | 성공 또는 실패 terminal 결과 전달 |
| bge-runtime | 내부 HTTP | worker → GPU runtime | 향후 문서 chunk embedding; 현재 미구현 |

Spring이 RabbitMQ message와 MinIO 원본의 생성 권한을 갖는다. worker는 Python 소유 `ai` schema의
쓰기 권한을 갖지만 `core` schema를 변경하지 않는다. callback이 성공해야 RabbitMQ message를 최종
성공 처리한다.

RabbitMQ topology 이름은 코드와 Spring 설정에서 동일해야 한다.

```text
main:  exchange ai.material.jobs / queue ai.material.jobs / routing key material.job
retry: exchange ai.material.retry / queue ai.material.jobs.retry / routing key material.retry
dead:  exchange ai.material.dead / queue ai.material.jobs.dlq / routing key material.dead
```

Spring callback은 `X-LiveClass-Timestamp`와 `X-LiveClass-Signature: v1=<HMAC-SHA256>`로 서명하고
`Idempotency-Key`, `X-Correlation-Id`를 함께 보낸다. Spring은 timestamp 허용 범위, signature와
event id 멱등성을 검증해야 한다.

## GPU 서버 embedding 이전 작업

현재 `wiring.py`는 `BgeM3EmbeddingModel`을 직접 생성하므로 로컬 CUDA worker가 필요하다. 운영 EC2
worker로 이전하려면 다음을 완료해야 한다.

1. worker의 embedding port를 구현하는 remote HTTP adapter를 추가한다.
2. `bge-runtime`과 model/revision, batch 순서, 1024차원, unit norm 계약 테스트를 공유한다.
3. 설정으로 remote endpoint, token, timeout, batch 크기를 주입한다.
4. `wiring.py`에서 로컬 CUDA adapter를 remote adapter로 교체한다.
5. worker CPU Docker image에서 PyTorch와 CUDA dependency가 제외됐는지 확인한다.
6. embedding timeout·429·503을 retryable job 실패로 분류하고 기존 active version을 유지한다.
7. RabbitMQ retry/DLQ와 Spring callback까지 실제 EC2↔GPU 서버 E2E를 검증한다.

이 작업 전에는 현재 worker image를 EC2 production worker 완료 상태로 간주하지 않는다.

### 현재 로컬 CUDA 실행

```bash
cd ai/ai-worker
uv sync --locked --extra embedding
uv run --locked --extra embedding python -m app.main
```

`embedding` extra는 PyTorch CUDA 13.0 빌드로 고정된다. 로컬과 향후 GPU runtime에는 NVIDIA
driver R580 이상이 필요하다. CUDA 사용 가능 여부는 기동 전 다음처럼 확인한다.

```powershell
uv run --locked --extra embedding python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

`AI_WORKER_EMBEDDING_DEVICE=cuda` 또는 `cuda:N`을 지정했는데 CUDA를 사용할 수 없으면 모델을
adapter를 조립할 때 실패한다. 운영에서 CPU로 자동 fallback하지 않는다. `cpu`는 명시적인 개발 진단에만
사용한다.

EC2에는 `embedding` extra를 설치하지 않는다. `bge-runtime`과 ai-api 질문 adapter는 구현됐지만
ai-worker용 remote embedding adapter는 아직 미구현이므로 현재 코드로 EC2에서 실제 material
embedding job 완료를 주장하지 않는다. RabbitMQ·MinIO·DB 인프라 E2E는
아래처럼 결정적 test embedder로 모델 실행과 분리해 검증한다.

Docker 로컬 실행은 루트 `RUN.md`의 `ingest` profile을 사용한다. 6GB GPU에서는 `rag` profile의
`bge-runtime`을 먼저 멈춰 모델을 이중 적재하지 않는다. migration은 CUDA dependency가 없는
`local-migration` image, worker는 `local-cuda` image로 분리되어 있다. SIGTERM 정리 시도 상한은
`AI_WORKER_SHUTDOWN_TIMEOUT_SECONDS`이며 Docker의 더 긴 stop grace가 최종 hard bound다.

실행 환경변수는 `ai/.env` 한 곳에서 관리한다. PowerShell에서는 실행 전에 다음처럼 주입한다.

```powershell
Get-Content ../.env | ForEach-Object {
  if ($_ -match '^[^#][^=]*=') {
    $name, $value = $_ -split '=', 2
    [Environment]::SetEnvironmentVariable($name, $value, 'Process')
  }
}
uv run python -m app.main
```

로컬 인프라는 저장소 루트에서 `docker compose up -d postgres rabbitmq minio`로 실행한다.
Spring은 `ai.material.jobs` direct exchange에 `material.job` routing key로 persistent message를
발행해야 한다.

DB migration은 runtime보다 높은 DDL 권한 계정으로 실행한다.

```bash
AI_WORKER_INSTANCE_ID=migration \
AI_WORKER_DATABASE_URL=postgresql+asyncpg://migration_user:secret@localhost:5432/liveclass \
uv run alembic upgrade head
```

runtime DB login은 `ai_app` role을 부여받아야 하며 `core` schema에는 쓸 수 없어야 한다.
`AI_WORKER_EMBEDDING_REVISION`에는 이동하는 `main` 대신 실제 배포한 BGE-M3 commit hash를 넣는다.
현재 기본 pin은 `5617a9f`다.

통합 테스트는 이름이 `_test`로 끝나는 전용 DB에서만 실행한다.

```bash
AI_WORKER_TEST_DATABASE_URL=postgresql+asyncpg://.../liveclass_ai_test \
AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB=1 \
uv run pytest
```

RabbitMQ·MinIO·PPTX parser·pgvector와 production wiring E2E는 로컬 인프라와 비공개 PPTX
경로를 명시적으로 opt-in한다. 이 테스트는 인프라 실패를 모델 성능과 분리하기 위해 결정적
1024차원 embedder를 사용한다.

```powershell
$env:AI_WORKER_TEST_DATABASE_URL='postgresql+asyncpg://liveclass:liveclass@localhost:5432/liveclass_ai_test'
$env:AI_WORKER_ALLOW_DESTRUCTIVE_TEST_DB='1'
$env:AI_WORKER_ALLOW_DESTRUCTIVE_TEST_BROKER='1'
$env:AI_WORKER_TEST_RABBITMQ_URL='amqp://liveclass:liveclass@localhost:5672/'
$env:AI_WORKER_TEST_MINIO_ENDPOINT='localhost:9000'
$env:AI_WORKER_TEST_PPTX_PATH=(Resolve-Path 'tests/fixtures/pptx/sample-lecture.pptx')
$env:AI_WORKER_RUN_E2E='1'
uv run pytest tests/test_material_ingestion_e2e.py -q
```

인프라 E2E는 INDEX·ACTIVE 전환·DELETE·poison DLQ·5초 지연 3회 retry 소진을 검증하고 테스트
bucket과 DB schema를 정리한다. PPTX 원문은 출력하지 않는다.

실제 BGE-M3 모델과 PPTX의 결합은 별도 model smoke로 확인한다.

```powershell
$env:AI_WORKER_TEST_PPTX_PATH=(Resolve-Path 'tests/fixtures/pptx/sample-lecture.pptx')
$env:AI_WORKER_RUN_REAL_EMBEDDING='1'
$env:AI_WORKER_EMBEDDING_DEVICE='cuda'
$env:AI_WORKER_EMBEDDING_BATCH_SIZE='4'
# 사내망에서 Hugging Face Xet 다운로드가 멈출 때 일반 HTTPS를 사용한다.
$env:HF_HUB_DISABLE_XET='1'
uv run --locked --extra embedding pytest -p no:cacheprovider tests/test_real_pptx_smoke.py -q
```

이 smoke는 실제 PPTX 전체 chunk를 BGE-M3로 처리하고 1024차원 unit norm과 CUDA peak memory
사용을 함께 검증한다. 로컬 GPU 결과는 실행 경로 증거이며 운영 GPU의 동시 STT 처리 용량을
보장하지 않는다.

전용 DB는 `_test`로 끝나고 `core`, `ai`, `alembic_version`이 모두 없는 빈 DB여야 한다. 테스트는
migration downgrade와 fixture schema 삭제를 수행하므로 공유 테스트 DB에는 이 opt-in을 사용하지 않는다.

관리 HTTP는 업무 API가 아니며 기본 `127.0.0.1:8011`에만 열린다.

- `GET /healthz`: 프로세스 생존
- `GET /readyz`: worker event loop 준비 상태

E4부터 readiness는 RabbitMQ 연결과 consumer 준비 상태도 함께 확인한다. 컨테이너 probe 때문에
`AI_WORKER_MANAGEMENT_HOST=0.0.0.0`을 사용하더라도 외부 ingress에는 포트를 노출하지 않는다.
