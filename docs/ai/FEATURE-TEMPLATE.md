# Python AI 기능 문서 템플릿

> 기능 목록: [README.md](README.md) · 공유 계약: [CONTRACT.md](../CONTRACT.md)

일반 CRUD 템플릿의 Controller/Service/Repository 표를 반복하지 않는다. Python AI 기능은 HTTP뿐 아니라 LiveKit job, RabbitMQ job, Redis Stream으로 시작되므로 **트리거와 경계**, **멱등성**, **실패·재시도**, **모델 품질**을 중심으로 기록한다.

| 기존 템플릿 항목 | Python AI 문서에서의 처리 |
|---|---|
| 기능 개요·요구사항·처리 제외 | `기능 경계`와 `핵심 불변식`으로 합친다. |
| 고정 sequence diagram | 비동기 주체가 셋 이상일 때만 사용한다. |
| Request/Response 필드 전체 | `CONTRACT.md`를 링크하고 기능에 필요한 의미만 쓴다. |
| 정렬·상태·중복 표 | 실제로 필요한 멱등성·순서·동시성 규칙만 쓴다. |
| Controller/Service/Repository·전체 컬럼 | 구현 뒤 `구현 메모`에 실제 파일만 연결한다. |
| 일반적인 400/404/500 | 이 기능의 retry, DLQ, degraded 동작으로 바꾼다. |
| 테스트 케이스 | 계약·동작·모델 품질·운영 완료 조건으로 나눈다. |

```yaml
feature_id: "AI-CP0-00"
feature_name: ""
services:
  - "ai-api | ai-worker | realtime-agent"
milestone: "CP0"
status: "outline | proposed | draft | ready | in_progress | done | deprecated"
owner: "AI"
last_updated: "YYYY-MM-DD"
triggers:
  - "HTTP | RabbitMQ | LiveKit | Redis Stream | scheduler"
contracts:
  - "CONTRACT.md의 절 또는 상세 연동 초안 링크"
related_decisions:
  - "ADR 링크"
```

---

## 1. 기능 경계

### 목적

<!-- 사용자 또는 시스템에 주는 결과를 1~2문장으로 쓴다. 모델/라이브러리 이름으로 목적을 대신하지 않는다. -->

### Python AI 책임

- <!-- Python AI가 직접 보장할 동작을 쓴다. -->

### 책임지지 않는 범위

- <!-- Spring 권한 검증, FE 렌더링, Egress 등 인접 팀 책임을 명시한다. -->

## 2. 트리거와 입출력

공유 payload를 통째로 복제하지 말고 정본 계약에 링크한다. 기능 이해에 필요한 의미와 불변식만 쓴다.

| 구분 | 내용 | 계약 |
|---|---|---|
| Trigger |  |  |
| Input |  |  |
| Output |  |  |
| Completion | 어떤 시점에 성공으로 보는가 |  |

```mermaid
sequenceDiagram
    participant Caller as 호출 주체
    participant AI as Python AI
    participant Dependency as 의존 시스템
    Caller->>AI: trigger
    AI->>Dependency: 처리
    Dependency-->>AI: 결과
    AI-->>Caller: output
```

<!-- 단순 동기 호출이면 sequenceDiagram은 삭제한다. -->

## 3. 처리 규칙

### 핵심 불변식

- <!-- 항상 참이어야 하는 규칙을 쓴다. -->

### 멱등성·순서·동시성

- <!-- 해당 없으면 "공유 경계를 넘는 재시도 없음"처럼 이유를 쓴다. -->

### 모델 품질 게이트

- <!-- 모델을 쓰지 않으면 이 절을 삭제한다. 샘플셋, 지표, 허용 기준을 쓴다. -->

## 4. 실패와 복구

| 상황 | Python 동작 | 재시도/DLQ | 사용자·운영 노출 |
|---|---|---|---|
|  |  |  |  |

코어 기능이 유지되는 degraded 동작을 반드시 쓴다.

## 5. 데이터와 관측성

### 소유 데이터

| 데이터 | 저장 위치 | 보존/갱신 기준 |
|---|---|---|
|  |  |  |

<!-- 영속 데이터가 없으면 "없음"이라고 쓰고 표를 삭제한다. -->

### 필수 관측 신호

- 로그: `correlationId` 또는 `jobId`/`sessionId`
- 지표: 처리량, 지연, 실패, 재시도 중 이 기능에 필요한 것
- 추적: 입력부터 출력까지 연결할 식별자

## 6. 완료 조건

### 계약·동작

- [ ] 공유 입출력이 `CONTRACT.md`에 확정되어 있다.
- [ ] 정상, 중복, 순서 역전, 의존 시스템 장애를 검증한다.
- [ ] 공유 필드·상태코드·이벤트는 양쪽 계약 테스트가 통과한다.

### 품질

- [ ] 고정 평가 샘플과 통과 기준이 있다.
- [ ] 지연·정확도·근거성 중 이 기능의 핵심 지표를 측정했다.

### 운영

- [ ] timeout, retry/DLQ, graceful shutdown 동작을 검증했다.
- [ ] AI 장애가 영상·채팅 등 코어 경로를 막지 않는다.

## 7. 열린 결정

| 항목 | 선택지/질문 | 결정 위치 |
|---|---|---|
|  |  | `CONTRACT.md` 또는 새 ADR |

## 8. 구현 메모

<!-- 실제 코드가 생긴 뒤에만 채운다. 파일이 없는데 예정 경로를 사실처럼 쓰지 않는다. -->

| 파일/모듈 | 역할 |
|---|---|
|  |  |
