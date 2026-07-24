# bge-runtime

`bge-runtime`은 BGE-M3 embedding만 제공하는 내부 GPU HTTP 서비스다. PostgreSQL, Redis,
RabbitMQ, MinIO, GMS credential을 갖지 않는다. 입력 text를 저장하지 않고 embedding 결과도
로그에 기록하지 않는다.

## 디렉터리 구조

```text
bge-runtime/
├─ app/
│  ├─ __init__.py
│  ├─ config.py       `BGE_RUNTIME_*` 환경변수 검증
│  ├─ embedding.py    CUDA 확인, 모델 lazy load, 직렬화된 BGE-M3 batch 추론
│  └─ main.py         FastAPI endpoint, 인증, request/response 검증, readiness
├─ tests/
│  ├─ test_api.py       HTTP 인증과 응답 계약 테스트
│  └─ test_embedding.py 모델 출력 차원·정규화·오류 테스트
├─ Dockerfile         CUDA Python runtime image
├─ pyproject.toml     서비스 dependency와 검사 설정
├─ uv.lock            고정 dependency
└─ README.md
```

## 책임

- 설정된 CUDA device가 없으면 시작에 실패한다. CPU로 자동 fallback하지 않는다.
- 고정된 model과 immutable revision만 허용한다.
- 입력 batch 수와 text 길이를 제한한다.
- 한 process 안의 모델 추론을 lock으로 직렬화해 GPU 동시 실행량을 제한한다.
- 입력 순서를 유지한 1024차원 unit-normalized dense vector를 반환한다.
- model, revision, 차원, 정규화 여부를 응답에 포함한다.
- model warmup이 끝난 뒤에만 readiness를 성공시킨다.

## HTTP 경계

### 관리 endpoint

- `GET /healthz`: process 생존 여부
- `GET /readyz`: CUDA 모델 warmup 완료 여부

### Embedding endpoint

```http
POST /internal/v1/embeddings
Authorization: Bearer <BGE_RUNTIME_INTERNAL_TOKEN>
Content-Type: application/json
```

```json
{
  "model": "BAAI/bge-m3",
  "revision": "5617a9f",
  "texts": ["질문 또는 문서 청크"]
}
```

응답은 요청과 같은 순서의 `embeddings`, `dimensions=1024`, `normalized=true`를 포함한다.
model/revision 불일치는 `409`, 인증 실패는 `401`, batch 초과는 `413`으로 거부한다.

현재 호출자는 `ai-api`다. 향후 `ai-worker`도 같은 endpoint를 호출한다. 호출자는 응답의 model,
revision, vector 개수와 차원을 다시 검증해야 한다.

## 로컬과 운영 배치

로컬에서는 `docker-compose.ai.local.yml`의 `rag` profile로 RTX 4050에 실행한다. 모델은
`ai-model-cache` volume에 저장한다. 검증 결과 BGE-M3 단일 질문 추론의 CUDA peak allocated는
약 2174 MiB였다.

운영에서는 GPU 서버에 독립 배포하고 EC2의 `ai-api`가 사설 HTTP 주소로 호출한다. 운영 이전에
다음을 완료해야 한다.

- GPU 서버 image registry와 배포 manifest
- 사설 network allowlist와 secret store
- 전송구간 보호 정책
- bounded concurrency와 overload 응답
- STT 동시 실행 시 VRAM·latency·throughput 측정
- 장애 시 EC2 client timeout과 retry 정책 검증

## 검증

```bash
cd ai/bge-runtime
uv sync --locked
uv run ruff check app tests
uv run pytest
```
