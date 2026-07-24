---
feature_id: "AI-CP3-02"
feature_name: "근거 기반 Q&A 스트리밍"
services:
  - "ai-api"
milestone: "CP3"
status: "in-progress"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "Spring 내부 HTTP + SSE"
contracts:
  - "CONTRACT.md §3-6"
  - "AI-BACKEND-INTEGRATION.md §3-3, §4-1 (구현 설명)"
related_decisions:
  - "songjeongki ADR-0005"
  - "songjeongki ADR-0006"
  - "songjeongki ADR-0011"
  - "songjeongki ADR-0014"
  - "canola ADR-0026"
---

# 근거 기반 Q&A 스트리밍

> 기능 목록: [README.md](../README.md) · 정본 계약: [CONTRACT §3-6](../../CONTRACT.md#3-6-spring--ai-api-근거-기반-qa-http--sse) · 구현 설명: [질문](../AI-BACKEND-INTEGRATION.md#3-3-챗봇-질문), [SSE](../AI-BACKEND-INTEGRATION.md#4-1-챗봇-sse) · 서비스 경계: [songjeongki ADR-0011](../../decisions/songjeongki/0011-ai-three-services.md)

## 1. 기능 경계

### 목적

현재 lesson의 PPTX와 자막만 근거로 질문에 답하고, 답변과 출처를 SSE로 지연 없이 Spring에 전달한다.

### Python AI 책임

- Spring이 전달한 lesson/session/현재 시점 scope를 검색 조건에 강제한다.
- FTS와 vector 검색 결과를 결합하고 답변에 사용한 근거를 식별한다.
- 충분한 근거가 없으면 추측 답변 대신 `INSUFFICIENT_EVIDENCE` 의미로 종료한다.
- LLM 토큰과 citation을 합의된 SSE 순서로 전달하고 연결 취소·timeout을 처리한다.
- 사용한 content/model/prompt version과 latency를 추적한다.

### 책임지지 않는 범위

- 사용자 로그인·수강 권한·질문 횟수·비용 정책은 Spring 책임이다.
- 브라우저는 `ai-api`를 직접 호출하지 않는다.
- Spring→FE SSE 중계, 개인 질문 기록 공개 정책, source 클릭 UI는 Spring/FE 책임이다.
- MVP에서 답변 cache나 lesson 사전 요약 계층을 추가하지 않는다.

## 2. 트리거와 입출력

| 구분 | 내용 | 계약 |
|---|---|---|
| Trigger | 권한 검증을 끝낸 Spring의 internal HTTP 요청 | `POST /internal/v1/rag/answers:stream` |
| Input | request 식별자, lesson/session scope, 질문, 현재 세션 시각. ROI는 MVP 제외 | [CONTRACT §3-6](../../CONTRACT.md#3-6-spring--ai-api-근거-기반-qa-http--sse) |
| Output | 답변 조각, 사용 근거, 정상/근거 부족/오류 종료 | [연동 초안 §4-1](../AI-BACKEND-INTEGRATION.md#4-1-챗봇-sse) |
| Completion | 정확히 하나의 `answer.done|answer.insufficient|answer.error` 전달 | [CONTRACT §3-6](../../CONTRACT.md#3-6-spring--ai-api-근거-기반-qa-http--sse) |

### MVP 확정 계약

- 내부 경로: `POST /internal/v1/rag/answers:stream`, `Accept: text/event-stream`, S2S bearer token 사용
- 입력: `requestId`, `lessonId`, `sessionId`, `question`, `contextTimeMs`; ROI는 MVP에서 제외
- SSE: `answer.delta` 반복 후 `answer.done` 정확히 1회. 근거 부족은 `answer.insufficient`, 실패는 `answer.error`로 종료하며 종료 event 뒤에는 추가 event를 보내지 않는다.
- citation은 `answer.done`에 포함하며 PPTX는 `materialId + page`, 자막은 `sessionId + startMs + endMs`를 제공한다.
- Spring 연결이 끊기면 불필요한 비용을 막기 위해 retrieval·LLM 작업을 취소한다.
- 동일 `requestId` 재호출은 새 model run을 만들지 않고 충돌로 거부한다. 응답 replay는 후속 기능이다.
- 질문·답변 본문은 MVP에서 Python DB에 영속 저장하지 않는다. 최소한의 model run·latency·error 관측 정보만 남기며 사용자 기록이 필요해지면 Spring 소유 여부와 보존 기간을 별도로 결정한다.

```mermaid
sequenceDiagram
    participant Spring
    participant API as ai-api
    participant DB as pgvector
    participant Model as model gateway
    Spring->>API: 검증된 질문과 scope
    API->>DB: FTS + vector + scope filter
    DB-->>API: caption/PPTX 후보
    alt 근거 충분
        API->>Model: 질문 + 제한된 근거
        Model-->>API: answer tokens
        API-->>Spring: SSE answer + citation + done
    else 근거 부족
        API-->>Spring: SSE insufficient
    end
```

## 3. 처리 규칙

### 핵심 불변식

- 다른 lesson/session의 chunk는 검색 결과와 prompt에 들어가지 않는다.
- citation은 실제 검색·생성에 사용한 source만 가리킨다.
- PPTX 근거는 material/page, 자막 근거는 세션 시간 범위로 역추적 가능해야 한다.
- 근거가 부족하면 모델의 일반 지식으로 빈칸을 채우지 않는다.
- 오류·취소를 정상 완료처럼 기록하지 않는다.
- ROI 입력과 vision 처리는 MVP에서 제외하고 후속 기능으로 분리한다.

### 멱등성·순서·동시성

- 한 요청의 모든 SSE event는 같은 request 식별자를 가진다.
- 동일 `requestId`가 다시 들어오면 `409`로 거부하고 새 model run을 만들지 않는다.
- 종료 event 뒤에 delta/citation을 보내지 않는다.
- 동시에 여러 질문을 받아도 request별 buffer와 취소 신호를 격리한다.
- MVP는 실시간 강의 중 자료가 변경되지 않는다는 도메인 전제를 둔다. 질문 시작 시 해당 lesson의 active material version과 `contextTimeMs`까지의 자막만 조회하고 model run에 version을 기록한다.

### 모델 품질 게이트

- 고정 평가셋에 자료 내 정답, 자막 내 정답, 두 source 결합, 근거 부족, 유사 lesson 오염, prompt injection 문장을 포함한다.
- retrieval recall, citation precision, groundedness, insufficient 판정, first-token latency를 측정한다.
- 모델/embedding/prompt 변경은 같은 평가셋 회귀 결과와 함께 승인한다.

## 4. 실패와 복구

| 상황 | Python 동작 | 재시도 | 사용자·운영 노출 |
|---|---|---|---|
| 검색 DB timeout | 생성 호출 없이 오류 종료 | 짧은 read retry만 | 안정적인 오류 code/correlation ID |
| 근거 없음 | 정상적인 insufficient 결과 | 재시도 없음 | `INSUFFICIENT_EVIDENCE` |
| LLM timeout/rate limit | stream 오류 종료, 미완성 답변 표시 | 정책 범위 내 provider retry | model error와 retry count |
| Spring 연결 종료 | downstream retrieval·model 생성을 즉시 취소 | 자동 재연결 없음 | cancelled count/cost |
| 잘못된 input | ai-api가 model 호출 전 `400`으로 거부 | 재시도 없음 | correlation ID |
| 권한 없음·lesson/session 관계 불일치 | `core` 정본을 가진 Spring이 ai-api 호출 전 `404`로 거부. ai-api는 반환 evidence의 PPTX lesson·caption session scope를 재검사 | 재시도 없음 | correlation ID |

Q&A 장애는 라이브 영상·채팅·자막과 다시보기 재생을 중단시키지 않는다.

## 5. 데이터와 관측성

| 데이터 | 저장 위치 | 보존/갱신 기준 |
|---|---|---|
| 질문·답변 본문 | MVP 영속 저장 안 함 | 기록 기능과 보존 정책 확정 뒤 재검토 |
| `model_run` | Python `ai` 스키마 | model/prompt/version·비용 추적 |
| retrieval trace | 로그 또는 제한 보존 data | 원문·개인정보 최소화 필요 |

- 로그: request/correlation ID, lesson/session scope, content/model version, 종료 상태
- 지표: time-to-first-byte/token, 전체 latency, retrieval/LLM latency, insufficient/error/cancel 비율, token cost
- 추적: citation에서 저장된 chunk/segment까지 연결

## 6. 완료 조건

- [x] internal endpoint, S2S 인증, request와 SSE event가 `CONTRACT.md`에 확정돼 있다.
- [ ] Spring proxy와 Python producer의 계약 테스트가 통과한다.
- [x] Python의 cross-lesson/session data leakage 테스트가 통과한다.
- [x] Python producer에서 정상 답변, 근거 부족, DB/LLM timeout, client disconnect, 잘못된 scope를 검증한다.
- [ ] 재시작 뒤에도 동일 `requestId`를 거부하는 공유·영속 registry와 model run 추적을 연결한다.
- [ ] 고정 RAG 평가셋의 retrieval·citation·groundedness·latency 기준을 만족한다.
- [ ] Python endpoint가 브라우저에 직접 노출되지 않음을 배포 설정에서 검증한다.

## 7. 열린 결정

| 항목 | 선택지/질문 | 결정 위치 |
|---|---|---|
| internal API/SSE 정본화 | **확정:** `CONTRACT.md §3-6`과 공유 fixture를 사용 | 계약 변경 시 공동 수정 |
| context window | 최초 기본값은 `contextTimeMs` 이전 5분, 실측 후 조정 | 후속 평가 ADR |
| retrieval | 최초 기본값: RRF top-k 8. RRF는 정렬에만 사용하고 cosine `0.25` 이상 또는 lexical match가 있는 후보만 채택. 절대 relevance threshold는 평가셋으로 조정, reranker 없음 | 후속 평가 ADR |
| 자료 변경 | 라이브 중 변경 금지 전제를 해제할 때 질문 시작 active version pinning·구 version 보존·재색인 완료 전환을 설계 | 후속 데이터 ADR |
| ROI | MVP 제외. 크기, MIME, 보존, vision 처리 범위 | 후속 보안/계약 |
| 질문 기록 | MVP 미저장. 필요 시 Spring/Python 역할과 보존 기간 | 후속 개인정보/스키마 계약 |
| 자막 citation 시작점 | 현재 E5 event에는 `audioEndMs`만 있어 선택된 첫 delta의 끝 시각을 `startMs`로 사용. 정확한 발화 시작점이 필요하면 caption 계약 확장 | 후속 자막 계약 |

## 8. 구현 메모

FastAPI internal SSE endpoint, request 중복 방지, active PPTX hybrid retrieval, E5 최근 자막 조합,
citation과 terminal event 순서, timeout·취소·scope 누출 방어를 구현했다. 실제 PostgreSQL 검색은
격리 DB 통합 테스트까지 통과했다.

운영 `run()`에는 아직 RAG service를 주입하지 않는다. ADR-0025의 원격 BGE-M3 질문 임베딩
adapter와 실제 LLM streaming adapter, Spring proxy end-to-end가 남아 있으며 이 경로는 완료 전까지
`503`으로 명시적으로 닫혀 있다. 현재 bounded in-memory request registry는 테스트·로컬용이며
production에는 재시작을 견디는 공유 registry가 필요하다.
