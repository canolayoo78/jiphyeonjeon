---
feature_id: "AI-CP3-03"
feature_name: "전문용어 후보와 근거 설명"
services:
  - "ai-worker"
  - "ai-api"
milestone: "CP3"
status: "deferred"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "자료·자막 ingestion"
  - "Spring 내부 용어 설명 HTTP"
contracts:
  - "CONTRACT.md §2 AI, §3-1, §3-3"
related_decisions:
  - "songjeongki ADR-0005"
  - "songjeongki ADR-0008"
  - "songjeongki ADR-0011"
---

# 전문용어 후보와 근거 설명

> 기능 목록: [README.md](../README.md) · 제품 계약: [CONTRACT.md](../../CONTRACT.md) · AI 3서비스: [songjeongki ADR-0011](../../decisions/songjeongki/0011-ai-three-services.md)

> **보류 상태:** 현재 MVP 구현 범위가 아니다. CP3 RAG의 자료 인덱싱과 Q&A가 안정화된 뒤 후보 생성·live 감지·요청 설명 중 도입 범위를 다시 결정한다. 아래 내용은 비교를 위한 Outline이며 공유 계약이 아니다.

## 1. 기능 경계

### 목적

강의 자료와 자막에서 학습에 중요한 전문용어를 근거와 함께 후보로 만들고, 사용자가 요청한 용어를 현재 lesson 범위 안에서 짧게 설명한다.

이 기능에는 실행 특성이 다른 두 흐름이 있다.

1. `ai-worker`: PPTX·자막 ingestion 중 용어 후보와 occurrence를 생성한다.
2. `ai-api`: Spring의 요청에 현재 문맥과 근거를 사용한 짧은 설명을 반환한다.

### Python AI 책임

- 용어 후보를 source 문장·slide·세션 시간과 연결한다.
- 같은 표기·약어·대소문자 변형의 중복 후보를 추적 가능한 방식으로 정규화한다.
- 설명 요청을 lesson/session 범위로 제한하고 자료 또는 발화 근거를 반환한다.
- 근거가 부족하면 일반 상식 설명을 공식 강의 근거인 것처럼 제시하지 않는다.
- 후보·model run은 `ai` 스키마에 보존하고 게시본을 직접 수정하지 않는다.

### 책임지지 않는 범위

- 어떤 후보를 학생에게 공개할지 검수·게시하는 책임은 강사/Spring에 있다.
- Spring의 `core.glossary_term`을 Python이 직접 쓰지 않는다.
- FE hover/popover 표시와 용어 강조 위치 계산은 Spring/FE 책임이다.
- 사전 전체를 미리 구축하거나 외부 범용 백과 기능으로 확장하지 않는다.

## 2. 트리거와 입출력

| 흐름 | Trigger | 결과 | 계약 상태 |
|---|---|---|---|
| 후보 생성 | PPTX·자막 chunk 준비 | 용어, occurrence, description 초안, evidence | payload 미정 |
| live enrichment | 새 안정화 자막 | 시간 범위가 있는 term 후보 event | `CONTRACT §3-3`에 event 이름만 존재 |
| 요청 설명 | Spring internal HTTP | 짧은 설명, evidence, 충분성 상태 | 외부 Spring URL만 정본에 존재 |

후보 생성과 요청 설명은 평가 데이터와 핵심 entity를 공유할 수 있지만, queue job과 HTTP 요청을 한 handler로 섞지 않는다.

## 3. 처리 규칙

### 핵심 불변식

- 모든 후보와 설명은 최소 하나의 lesson 범위를 가진다.
- occurrence는 PPTX slide 또는 자막 세션 시간으로 역추적 가능해야 한다.
- 후보는 게시본이 아니며 자동으로 학생 공개 상태가 되지 않는다.
- 같은 용어라도 lesson별 의미가 다를 수 있으므로 전역 설명으로 덮어쓰지 않는다.
- 강의 근거가 없으면 insufficient로 처리하거나 일반 설명임을 명시적으로 구분한다.

### 멱등성·순서·동시성

- 같은 material/segment version의 재처리는 후보를 중복 append하지 않는다.
- source 삭제·교체 시 직접 연결된 evidence와 후보 유효성을 재평가한다.
- 이미 강사가 게시한 core 용어를 Python 재처리가 무단 수정하지 않는다.
- 설명 HTTP 요청은 request별 model run과 취소 상태를 격리한다.

### 모델 품질 게이트

- 한국어 강의의 영문 class/API 이름, 약어, 복합 명사, 일반어와 전문어 경계를 포함한 샘플을 만든다.
- 후보 precision/recall, 중복 병합 정확도, evidence 적합도, 설명 groundedness를 측정한다.
- 후보 수를 늘리는 것보다 잘못된 자동 강조를 줄이는 precision을 MVP에서 우선한다.

## 4. 실패와 복구

| 상황 | Python 동작 | 재시도 | 사용자·운영 노출 |
|---|---|---|---|
| 후보 생성 모델 실패 | 원본 chunk는 유지, 후보 단계만 실패 | RabbitMQ 정책에 따라 재시도/DLQ | stage 실패 |
| 근거 없음 | 후보 보류 또는 설명 insufficient | 자동 반복 없음 | 근거 부족 상태 |
| source 삭제 | 연결된 후보를 비활성/재평가 | material lifecycle과 함께 처리 | orphan evidence 지표 |
| 설명 LLM timeout | 안정적인 오류로 종료 | 제한 재시도 | 용어 설명만 degraded |
| 중복 후보 | 정규화 key로 병합/연결 | 해당 없음 | merge/dedupe 지표 |

용어 기능 장애는 자료 열람, 자막, 영상, 채팅을 막지 않는다.

## 5. 데이터와 관측성

| 데이터 | 저장 위치 | 보존/갱신 기준 |
|---|---|---|
| `glossary_candidate` | Python `ai` 스키마 | source/content version 단위 |
| occurrence/evidence 연결 | Python `ai` 스키마 | source 삭제·교체와 함께 갱신 |
| 게시 `glossary_term` | Spring `core` 스키마 | Python 쓰기 금지 |
| 설명 `model_run` | Python `ai` 스키마 | model/prompt version 추적 |

- 로그: lesson/session/material/segment 식별자, candidate/model run, evidence source
- 지표: candidates per source, dedupe ratio, evidence-less ratio, 설명 latency/error
- 추적: 후보·설명에서 source chunk/segment와 게시본 파생 관계 연결

## 6. 완료 조건

- [ ] 후보·live term event·설명 API 중 MVP 범위를 합의했다.
- [ ] 내부 설명 endpoint와 request/response/error 계약을 `CONTRACT.md`에 반영했다.
- [ ] 후보 event/callback과 게시 흐름의 양쪽 계약 테스트가 통과한다.
- [ ] source 추가·재처리·삭제와 게시본 비침범을 검증한다.
- [ ] 고정 평가셋의 후보 precision/recall·evidence·groundedness 기준을 만족한다.
- [ ] 용어 장애 중 코어와 다른 AI 기능이 계속 동작함을 확인한다.

## 7. 열린 결정

| 항목 | 선택지/질문 | 결정 위치 |
|---|---|---|
| MVP 범위 | 후보 생성, live 감지, 요청 설명 중 어디까지인가 | CP3 범위 결정 |
| 내부 endpoint | path, 동기 JSON 또는 SSE, 오류 의미 | `CONTRACT.md` |
| 후보 전달 | HTTP callback, RabbitMQ result, Redis live event | ADR + `CONTRACT.md` |
| 정규화 | 표기 변형 key와 lesson별 동음이의어 처리 | 데이터 ADR |
| 게시 연계 | 후보 version과 core 게시본의 파생 관계 | 스키마 계약 |
| 외부 지식 | 강의 근거 밖 일반 정의 사용 허용 여부 | 제품/품질 결정 |

## 8. 구현 메모

현재는 보류된 Outline이다. 선행 RAG 기능을 구현한 뒤 MVP 범위와 입력·출력 계약을 확정할 때 Draft로 올린다.
