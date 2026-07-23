---
feature_id: "AI-CP3-01"
feature_name: "PPTX 지식화와 인덱스 수명주기"
services:
  - "ai-worker"
milestone: "CP3"
status: "draft"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "RabbitMQ material job"
contracts:
  - "CONTRACT.md §3-1, §3-2"
  - "AI-BACKEND-INTEGRATION.md §3-1, §3-2, §4-3 (구현 설명)"
related_decisions:
  - "ADR-0005"
  - "ADR-0011"
  - "ADR-0012"
  - "canola ADR-0015"
  - "canola ADR-0021"
  - "canola ADR-0022"
---

# PPTX 지식화와 인덱스 수명주기

> 기능 목록: [README.md](../README.md) · 공유 계약: [배치 job](../../CONTRACT.md#3-1-spring--ai-배치-잡-rabbitmq), [결과 callback](../../CONTRACT.md#3-2-ai--spring-callback-http-서명) · 구현 설명: [PPTX 등록](../AI-BACKEND-INTEGRATION.md#3-1-pptx-등록-이벤트), [삭제](../AI-BACKEND-INTEGRATION.md#3-2-pptx-삭제-이벤트)

## 1. 기능 경계

### 목적

MinIO에 저장된 PPTX를 검색 가능한 강의 지식으로 변환하고, 자료 추가·재등록·삭제가 해당 자료의 chunk와 embedding에 정확히 반영되게 한다.

### Python AI 책임

- RabbitMQ job을 멱등하게 소비하고 MinIO의 안정적인 object reference로 PPTX를 읽는다.
- slide 순서와 출처를 보존해 텍스트를 파싱하고 chunk를 만든다.
- chunk embedding과 검색 metadata를 Python 소유 `ai` 스키마에 저장한다.
- 자료 단위 증분 추가·교체·삭제를 처리한다.
- 삭제 job에서는 `inputRef`의 원본 객체와 해당 자료의 AI index를 모두 멱등하게 삭제한다.
- 성공·실패 상태를 서명 HTTP callback으로 Spring에 보고한다. 세부 재시도와 진행률 이벤트는 후속 단계에서 확장한다.

### 책임지지 않는 범위

- presigned upload 발급, 파일 확장자/MIME 1차 검증, lesson 상태·게시 조건은 Spring 책임이다.
- Python이 `core.material_asset`이나 lesson 상태를 직접 수정하지 않는다.
- 원본 PPTX bytes를 Spring HTTP 경유로 전달받지 않는다.
- 자료와 무관한 기존 index 전체를 매번 재생성하지 않는다.

## 2. 트리거와 입출력

| 구분 | 내용 | 계약 |
|---|---|---|
| Trigger | Spring outbox에서 발행된 durable RabbitMQ job | [CONTRACT §3-1](../../CONTRACT.md#3-1-spring--ai-배치-잡-rabbitmq) |
| Input | `MATERIAL_INDEX|MATERIAL_DELETE`, job/idempotency 식별자, lesson/material 식별자와 version, 필수 `inputRef` | [CONTRACT §3-1](../../CONTRACT.md#3-1-spring--ai-배치-잡-rabbitmq) |
| Output data | slide 출처가 있는 chunk와 embedding, 파싱 metadata | Python `ai` 스키마 |
| Output status | `SUCCEEDED|FAILED` terminal 상태와 실패 시 최소 error | [CONTRACT §3-2](../../CONTRACT.md#3-2-ai--spring-callback-http-서명) |
| Completion | index는 DB 반영, delete는 원본 객체와 AI index 삭제, 공통으로 callback 성공 후 input ACK | retry/DLQ 상세는 E4에서 확정 |

```mermaid
sequenceDiagram
    participant Spring
    participant MQ as RabbitMQ
    participant Worker as ai-worker
    participant MinIO
    participant DB as PostgreSQL+pgvector
    Spring->>MQ: outbox 기반 material job
    MQ->>Worker: deliver
    Worker->>MinIO: bucket/objectKey 읽기
    Worker->>Worker: parse → chunk → embed
    Worker->>DB: material 단위 원자적 반영
    Worker-->>Spring: 결과 상태
    Worker->>MQ: ACK
```

## 3. 처리 규칙

### 핵심 불변식

- 모든 chunk는 `lessonId`, `materialId`, slide/page 출처와 원문 위치로 역추적할 수 있다.
- 같은 `materialId`를 다시 처리하면 이전 version과 혼합하지 않고 새 결과로 원자적으로 수렴한다.
- 한 자료의 실패가 다른 활성 자료의 검색 가능성을 제거하지 않는다.
- 삭제는 해당 `materialId`에서 파생된 chunk·embedding·직접 근거만 대상으로 한다.
- 삭제는 job의 `inputRef`가 가리키는 원본 객체도 대상으로 하며 Spring은 worker 성공 전 원본을 먼저 삭제하지 않는다.
- 만료될 수 있는 presigned URL 대신 `bucket + objectKey`를 job input으로 사용한다.

### 멱등성·순서·동시성

- `idempotencyKey` 또는 확정된 동등 키로 완료 job을 중복 실행하지 않는다.
- 같은 자료의 REGISTER/DELETE 순서 역전이 오래된 상태를 복구하지 못하게 version 또는 operation 순서를 검증한다.
- DB 반영 전에는 input ACK를 하지 않는다.
- DB 성공 뒤 결과 보고가 실패한 경우에도 전체 파싱을 무조건 다시 하지 않도록 job_run과 결과 발행 상태를 분리한다.

### 모델 품질 게이트

- MVP 고정 PPTX 샘플은 `python-pptx`가 직접 읽을 수 있는 slide text, text box, 기본 표, 코드성 텍스트, 한글·영문 혼용과 빈 slide를 포함한다.
- 이미지 OCR, 이미지 안의 표, 도형 의미 추론, 외부 변환이 필요한 객체와 고급 speaker note 처리는 후속 범위다.
- slide 번호·텍스트 추출 정확성, chunk 출처 보존, 검색 recall을 측정한다.
- embedding 모델·차원·index 변경은 기존 자료 재색인 계획과 함께 ADR에 남긴다.

## 4. 실패와 복구

| 상황 | Python 동작 | 재시도/DLQ | 사용자·운영 노출 |
|---|---|---|---|
| object 없음/접근 거부 | 처리 중단, 비재시도 또는 설정 오류 분류 | 원인별 분리 | material/job 실패 reason |
| 손상 PPTX | 파싱 결과를 저장하지 않음 | 자동 반복 금지, DLQ | 안전한 실패 코드 |
| embedding 일시 장애 | 해당 job을 실패 처리하고 기존 active index 유지 | 자동 재시도는 후속 | stage와 error code |
| DB transaction 실패 | 부분 index 노출 금지 | retry | 저장 실패 지표 |
| 결과 보고 실패 | DB 결과는 보존하고 callback 실패를 기록 | durable callback retry/outbox는 후속 | callback pending |
| 삭제 실패 | 기존/잔여 data를 식별하고 재삭제 가능하게 유지 | retry/DLQ | orphan index 지표 |

## 5. 데이터와 관측성

| 데이터 | 저장 위치 | 보존/갱신 기준 |
|---|---|---|
| parsed document/chunk | Python `ai` 스키마 | material version 단위 교체·삭제 |
| embedding | pgvector | chunk와 같은 lifecycle |
| `job_run`, `model_run` | Python `ai` 스키마 | 재시도·모델 version 추적 정책 필요 |

- 로그: `jobId`, `idempotencyKey`, `lessonId`, `materialId`, operation, stage, correlation ID
- 지표: stage latency, queue age, retry/DLQ, slides/chunks 처리량, orphan count
- 추적: Spring operation → Rabbit message → AI rows → 결과 event/callback 연결

## 6. 완료 조건

- [x] RabbitMQ envelope가 `CONTRACT.md`에 확정돼 있다.
- [ ] exchange/queue/routing key와 retry/DLQ는 E4에서 확정한다.
- [x] MVP 결과 transport는 기존 `CONTRACT.md §3-2`의 서명 HTTP callback으로 정했다.
- [ ] 등록, 동일 job 중복, 재등록, 증분 추가, 삭제, 순서 역전을 계약·통합 테스트로 검증한다.
- [ ] 손상 파일, MinIO/embedding/DB/결과 보고 장애와 DLQ 복구를 검증한다.
- [ ] 고정 PPTX 평가셋의 파싱·출처·검색 품질 기준을 만족한다.
- [x] Python runtime role이 `core` 스키마를 쓰지 못하는 권한 테스트가 있다.

## 7. 열린 결정

| 항목 | 선택지/질문 | 결정 위치 |
|---|---|---|
| job envelope | **확정:** `MATERIAL_INDEX|MATERIAL_DELETE`, 두 작업 모두 `inputRef` 필수 | `CONTRACT.md §3-1` |
| 결과 transport | **MVP: 서명 HTTP callback.** 구현이 단순하고 기존 계약을 재사용한다. RabbitMQ `material.status`는 결과 내구성·독립 재소비가 필요해질 때 도입 | canola ADR-0015 + `CONTRACT.md` |
| 단계/progress | stage enum과 발행 빈도 | `CONTRACT.md` |
| material version | **확정:** 늦은 재등록·삭제가 최신 상태를 되돌리지 못하도록 단조 증가 `materialVersion` 사용 | `CONTRACT.md §3-1` |
| parsing 범위 | **MVP: PPTX에서 직접 추출되는 텍스트와 기본 표.** 이미지 OCR·도형 의미 추론·외부 변환은 후속 | canola ADR-0015 |
| transaction 경계 | **versioned shadow rows 생성 후 active version을 짧은 transaction으로 교체.** 이전 active index는 성공 전까지 유지하고 교체 후 정리 | canola ADR-0015 |

### 임베딩 교체에서 고려할 것

기존 row를 먼저 삭제하고 새 embedding을 넣으면 처리 도중 검색 결과가 비거나 일부 slide만 노출될 수 있다. 반대로 대량 insert 전체를 한 transaction에 묶으면 lock·WAL·rollback 비용이 커진다. MVP는 새 `materialVersion`의 chunk와 embedding을 비활성 상태로 완성한 뒤, 검증에 성공했을 때 active version pointer만 짧게 원자 전환한다. 실패하면 새 version만 폐기하고 기존 검색 결과는 유지한다. 모델명·차원·chunk 전략도 version metadata에 남겨 이후 재색인 대상을 구분한다.

## 8. 구현 메모

E3에서 Alembic `0001_rag_index_storage`, BGE-M3 `vector(1024)` storage adapter, shadow
version 전환·stale delete·권한 통합 테스트까지 구현했다. RabbitMQ·MinIO·실제 embedding 호출과
callback 조립은 E4 범위다.
