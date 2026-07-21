---
feature_id: "AI-CP2-03"
feature_name: "Markdown 정제 자막"
services:
  - "realtime-agent 또는 ai-worker (미확정)"
milestone: "2주차 후속/CP4"
status: "deferred-week-2"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "안정화된 live caption 묶음"
contracts:
  - "AI-BACKEND-INTEGRATION.md §4-2 Markdown 정제 자막 (제안)"
related_decisions:
  - "ADR-0008"
  - "ADR-0012"
  - "canola ADR-0012"
  - "canola ADR-0013 (보류)"
---

# Markdown 정제 자막

> 기능 목록: [README.md](../README.md) · 현재 제안: [Markdown 정제 자막](../AI-BACKEND-INTEGRATION.md#markdown-정제-자막)

> **보류 상태:** 실시간 자막 AI-CP2-02와 분리하며 MVP 1주차에는 구현하지 않는다. 아래 내용은 2주차 재검토를 위한 선택지 비교이지 채택 계약이 아니다.

## 1. 기능 경계

### 목적

실시간 자막을 그대로 덮어쓰지 않고, 여러 발화를 묶은 읽기 좋은 Markdown 블록을 별도로 누적해 강의 노트와 다시보기 문맥으로 사용한다.

### Python AI 책임

- room-bound agent의 live delta를 시간 순서대로 누적해 block을 만든다.
- STT와 독립적인 single-flight refiner task를 운영하고 정제 중에도 다음 delta를 계속 수집한다.
- 원문 의미와 시간 범위를 보존하며 문장·구조를 정제한다.
- 같은 block 재처리가 중복 누적되지 않도록 안정적인 identity를 제공한다.
- live caption보다 늦어도 되는 처리 지연과 backlog를 관리한다.

### 책임지지 않는 범위

- 현재 발화 한 줄을 즉시 보여주는 live caption 경로는 [AI-CP2-02](AI-CP2-02-live-caption-streaming.md)가 담당한다.
- Java의 DB upsert, FE 정제 자막 창, 강사의 게시·검수 UI는 Python 책임이 아니다.
- Python은 정제 자막을 DB에 저장하지 않고 `ai:captions:refined`에 발행한다.
- 영상 seek/뒤로가기 이벤트를 Python이 받을 필요는 없다.

## 2. 트리거와 입출력

| 구분 | 내용 | 계약 |
|---|---|---|
| Trigger | `.`, `?`, `!`, 줄바꿈 delta, 600자 hard limit 또는 세션 종료 flush | canola ADR-0013의 보류된 후보 |
| Input | 같은 room-bound job의 STT task가 in-memory bounded queue로 tee한 live delta | canola ADR-0013의 보류된 후보 |
| Output | 안정적인 block identity, 시간 범위, Markdown | [연동 초안 §4-2](../AI-BACKEND-INTEGRATION.md#markdown-정제-자막) |
| Consumer | Spring 저장/upsert와 화면 전달 | 정본 반영 전 |
| Completion | block 발행이 성공하거나 재처리 가능한 상태로 남음 | ACK 계약 미정 |

```mermaid
sequenceDiagram
    participant STT as room-bound STT task
    participant Queue as bounded in-memory queue
    participant Refiner as single-flight refiner task
    participant Redis as Redis Streams
    participant Spring
    STT->>Redis: live delta 발행
    STT->>Queue: 같은 delta tee
    Queue->>Refiner: delta 순서대로 전달
    Refiner->>Refiner: collectingBuffer 누적
    Refiner->>Refiner: pendingBlock snapshot 정제
    Refiner->>Redis: 정제 block 발행
    Redis-->>Spring: 독립 consumer group 전달
    Spring->>Spring: identity 기준 upsert
```

## 3. 처리 규칙

### 핵심 불변식

- live caption과 refined block은 서로 다른 출력이며 한 stream event로 합치지 않는다.
- 한 block은 여러 live segment를 포함할 수 있지만, 서로 겹치거나 역전된 시간 범위를 무단 생성하지 않는다.
- Markdown은 원문에 없는 사실을 추가하지 않는다.
- 정제 실패가 live caption 발행을 지연시키지 않는다.
- 원본 delta sequence 범위와 사용한 model/prompt version을 추적할 수 있어야 한다.

### MVP block 경계

초기 구현은 별도 VAD·주제 분류 없이 문자열만 보고 결정한다.

1. delta를 순서대로 `collectingBuffer`에 append한다.
2. `.`, `?`, `!`, 줄바꿈이 나오면 해당 문자까지 즉시 하나의 `pendingBlock`으로 확정한다.
3. 공백은 단어 경계로만 보며 block을 확정하지 않는다.
4. 문장부호 없이 600자를 넘으면 600자 이내의 가장 최근 공백에서 분리한다. 공백도 없으면 600자에서 강제 분리한다.
5. 세션 종료 시 남은 글자는 길이와 관계없이 마지막 block으로 flush한다.

`600`은 MVP의 안전 상한이며 정제 품질 최적값을 의미하지 않는다. 환경설정으로 변경 가능하게 두되 초기 기본값은 모든 환경에서 동일하게 사용한다.

### 멱등성·순서·동시성

- refiner task는 방마다 하나만 유지되는 비동기 소비 루프다. delta마다 task를 새로 생성하지 않는다.
- block 경계에서 현재 입력을 immutable `pendingBlock`으로 고정한다.
- `pendingBlock`을 정제하는 동안 새 delta는 다음 `collectingBuffer`에 계속 누적한다.
- 정제는 single-flight로 실행하며 STT task와 `ai:captions:live` 발행을 기다리게 하지 않는다.
- bounded queue의 크기와 queue full 처리 정책은 구현 전 결정한다.

- 같은 입력 구간의 재처리는 같은 block을 갱신하거나 새 version으로 명시해야 하며 중복 append하지 않는다.
- 제안 초안의 upsert key는 `sessionId + blockId`지만 정본 계약에 아직 없다.
- 늦게 도착한 block이 더 최신 version을 덮어쓰지 않게 revision 규칙이 필요하다.
- 방별 상태를 격리하고 서로 다른 세션의 segment를 같은 block으로 묶지 않는다.

### 모델 품질 게이트

- 원문 의미 보존, 누락, 환각, Markdown 유효성, block 경계 자연스러움을 고정 샘플로 평가한다.
- 전문용어 표기는 자료 근거와 충돌하지 않아야 한다.
- 통과 수치와 허용 처리 지연은 CP2/CP4 범위를 정한 뒤 확정한다.

### MVP 이후 선택·실험 사항

- 문장부호 전에 최소 글자 수 또는 최소 시간을 요구할지
- 너무 짧은 인접 문장을 하나의 block으로 병합할지
- VAD pause를 보조 경계로 사용할지
- 주제 전환 모델을 경계 판단에 사용할지
- hard limit `600`을 품질·지연 측정에 따라 조정할지
- 한국어 종결 표현을 문장부호가 없는 경우의 경계로 추정할지

각 항목은 기본 규칙과 같은 강의 샘플로 block 자연스러움, 정제 지연, 누락·환각을 비교하고 개선 근거가 있을 때만 채택한다.

### 동시 room과 메모리 안전성

방별 자막 문자열 buffer 자체는 작지만, 동시 방송 수가 늘면 방마다 유지하는 audio/model session, queue와 backlog가 선형으로 증가한다. 특히 무제한 audio queue나 `pendingBlock` backlog, 종료되지 않은 room job은 Python RAM과 GPU VRAM 고갈을 일으킬 수 있다.

- 방마다 필요한 것은 격리된 상태와 task이며, 모델을 방마다 새로 로드한다는 뜻이 아니다. 모델/runtime 공유 가능 여부는 Nemotron 동시 streaming 실험으로 검증한다.
- audio/delta/pending-block queue와 `collectingBuffer`는 항목 수 또는 시간·문자 수 기준의 명시적 상한을 둔다.
- 정제 queue가 가득 차도 STT와 `ai:captions:live` 발행을 block하지 않는다. 정제만 degraded 처리하고 누락 범위를 기록한다.
- agent replica는 RAM, GPU VRAM, STT real-time factor와 backlog 측정 결과에 따라 최대 동시 room 수를 제한한다.
- room 종료 시 task, queue, model session을 모두 정리하고 orphan job을 관측한다.
- 필수 지표는 active room, queue depth, backlog duration, process RSS, GPU VRAM, dropped refinement input이다.

## 4. 실패와 복구

| 상황 | Python 동작 | 재시도/회수 | 사용자·운영 노출 |
|---|---|---|---|
| 입력 segment 누락 | 불완전 block 확정을 보류하거나 gap 표시 | 지연 허용 범위 내 대기 | backlog/gap 지표 |
| LLM 정제 실패 | live 원본 유지, 해당 block만 실패 | 제한 재시도 또는 후처리 job | 정제 자막 degraded |
| Redis 발행 실패 | block을 재발행 가능한 상태로 보존 | 재시도 정책 필요 | publish failure |
| 중복 전달 | 동일 identity로 수렴 | Spring upsert와 계약 테스트 | dedupe count |
| 세션 종료 | 남은 입력을 flush하거나 명시적으로 미처리 기록 | 종료 job 재실행 가능 | unflushed range |
| 동시 room 증가·정제 backlog | bounded queue와 replica별 admission limit 적용 | 정제만 degraded, live STT 유지 | RSS·VRAM·queue depth·dropped input |

## 5. 데이터와 관측성

정제 block은 Python DB에 저장하지 않는다. Python은 `ai:captions:refined`에 발행하고 Java가 `sessionId + blockId` 기준으로 저장한다.

- 로그: `sessionId`, `blockId`, source segment 범위, model/prompt version, revision
- 지표: input-to-refined latency, backlog duration, retry, hallucination/quality evaluation result
- 추적: refined block에서 원본 segment 목록으로 역추적 가능해야 함

## 6. 완료 조건

- [x] live `caption.delta`와 Markdown block을 별도 stream으로 분리했다.
- [ ] producer 실행 위치와 입력 source를 canola ADR-0013 재검토로 확정한다.
- [ ] refined identity, revision, ACK/upsert 세부 계약을 `CONTRACT.md`에 반영했다.
- [ ] live와 refined 소비자가 서로 독립적으로 실패·복구되는 통합 테스트가 통과한다.
- [ ] 문장부호·600자 hard limit·종료 flush 경계 테스트가 통과한다.
- [ ] 의미 보존·Markdown 유효성·지연 품질 게이트를 통과한다.
- [ ] 세션 종료 flush와 중복 재처리를 검증한다.
- [ ] 합의된 동시 room 부하에서 queue 상한, RSS·GPU VRAM과 live STT 비차단을 검증한다.

## 7. 열린 결정

| 설계 축 | 선택지 A | 선택지 B | 2주차 검토 기준 |
|---|---|---|---|
| 실행 주체 | `realtime-agent`: 같은 room의 delta를 바로 받아 지연이 짧음. 대신 STT와 CPU/GPU·장애가 결합 | `ai-worker`: 라이브와 자원·실패가 격리되고 재처리에 유리. 대신 durable 입력 계약과 지연 증가 | 실시간 정제가 꼭 필요한지, 종료 후 정제로 충분한지 |
| 입력 방식 | bounded in-memory tee: 단순하고 빠르나 agent crash 시 유실 | Redis/RabbitMQ durable input: 복구 가능하나 계약·운영 복잡도 증가 | 허용 유실과 재처리 요구 |
| 포화 정책 | queue full에서 오래된 정제 입력 drop 후 gap 기록 | live STT에 backpressure | live 자막 비차단 원칙상 전자를 우선 검토 |
| 저장 멱등 | `sessionId + blockId + revision` upsert | append-only refined block | 수정·재정제 UX와 원문 추적 요구 |
| ACK/실패 | Java 저장 ACK 후 완료 | worker 내부 저장 후 결과 event | 최종 저장 권위와 transport 결정 |

| 항목 | 선택지/질문 | 결정 위치 |
|---|---|---|
| CP 범위 | 라이브 중 연속 정제(CP2), 종료 후 2-pass(CP4), 둘 다 | 로드맵/ADR |
| 실행 위치 | room-bound `realtime-agent` job 내부 single-flight refiner task | canola ADR-0013 보류 후보 |
| 입력 source | STT task가 같은 job의 bounded in-memory queue로 tee한 live delta | canola ADR-0013 보류 후보 |
| 저장 위치 | Java 소유 저장소 후보 | 정제 계약 재검토 필요 |
| MVP block 정책 | 문장부호 즉시 분리, 600자 hard limit, 종료 flush | canola ADR-0013 보류 후보 |
| block 고도화 | 최소 문맥, 시간/VAD pause, 주제 전환, 문장 병합 | 선택 실험 후 ADR 보완 |
| 용량 정책 | queue 상한, queue full 동작, replica당 최대 동시 room 수 | Nemotron 부하 테스트/운영 설정 |

## 8. 구현 메모

이 기능은 **2주차 보류 기능**이다. 실행 위치, 입력 source, queue 포화 정책, 저장 upsert key와 ACK/실패 계약을 canola ADR-0013에서 다시 채택하기 전에는 구현 착수 상태로 올리지 않는다.
