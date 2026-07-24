# AI service contracts

이 디렉터리는 Spring과 Python AI 서비스가 공유하는 메시지·HTTP payload를 실행 가능하게 검증한다.
사람이 읽는 계약의 정본은 [`docs/CONTRACT.md`](../../docs/CONTRACT.md)이며, 이 디렉터리는 JSON
Schema와 대표 fixture만 소유한다.

## 디렉터리 구조

```text
contracts/
├─ schemas/
│  ├─ material-job.schema.json          RabbitMQ 자료 index/delete 작업
│  ├─ ai-job-status.schema.json         worker → Spring terminal callback
│  ├─ caption-stream-entry.schema.json  realtime-agent → Redis 자막 event
│  ├─ rag-answer-request.schema.json    Spring → ai-api 질문 요청
│  └─ rag-answer-event.schema.json      ai-api → Spring SSE event
├─ fixtures/
│  ├─ material-index.valid.json
│  ├─ material-delete.valid.json
│  ├─ ai-job-status-*.valid.json
│  ├─ caption-*.valid.json
│  ├─ rag-answer-request.valid.json
│  └─ answer-*.valid.json
└─ README.md
```

## 경계별 producer와 consumer

| 계약 | Producer | Transport | Consumer |
|---|---|---|---|
| material job | Spring | RabbitMQ | `ai-worker` |
| AI job status | `ai-worker` | 서명된 내부 HTTP | Spring |
| caption stream entry | `realtime-agent` | Redis Stream | `ai-api`, Spring 자막 consumer |
| RAG answer request | Spring | 내부 HTTP | `ai-api` |
| RAG answer event | `ai-api` | SSE | Spring |

`courseId`, `lessonId`, `materialId`는 JSON UUID 문자열이며 PostgreSQL에서는 native `uuid`로 저장한다.
API와 메시지 field는 `camelCase`를 사용한다. DB column은 `snake_case`를 사용한다.

`bge-runtime` embedding HTTP는 현재 Python 내부 인프라 계약이며 이 디렉터리의 Spring 공유 계약에
포함하지 않는다. 정본은 ADR-0029와 `bge-runtime` API 테스트다. Spring이 이 endpoint를 직접
호출하게 되면 `docs/CONTRACT.md`와 이 디렉터리에 함께 추가해야 한다.

## 변경 규칙

계약 field, enum, 상태코드 또는 terminal event 규칙을 변경할 때는 같은 변경에서 다음을 수행한다.

1. `docs/CONTRACT.md`를 수정한다.
2. 해당 JSON Schema를 수정한다.
3. valid/invalid fixture를 수정하거나 추가한다.
4. producer와 consumer 양쪽의 계약 테스트를 수정한다.
5. 호환성이 깨지면 versioning 또는 전환 순서를 ADR로 남긴다.
