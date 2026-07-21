---
feature_id: "AI-CP2-02"
feature_name: "교체 가능한 스트리밍 STT와 실시간 자막 delta"
services:
  - "realtime-agent"
milestone: "CP2"
status: "mvp-ready"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "LiveKit 강사 microphone audio track"
contracts:
  - "CONTRACT.md §3-3"
  - "AI-BACKEND-INTEGRATION.md §4-2"
related_decisions:
  - "ADR-0008"
  - "ADR-0013"
  - "canola ADR-0012"
  - "canola ADR-0015"
  - "canola ADR-0017"
---

# 교체 가능한 스트리밍 STT와 실시간 자막 delta

> 기능 목록: [README.md](../README.md) · 공유 계약: [CONTRACT §3-3](../../CONTRACT.md#3-3-ai--spring-실시간-redis-streams-stt자막) · 결정: [canola ADR-0012](../../decisions/canola/0012-live-caption-delta-stream-contract.md)

## 0. 채택한 결론

- STT는 공통 `StreamingSttEngine` 계약으로 교체 가능하게 만들고, 최초 기본 adapter로 `nemotron-3.5-asr-streaming-0.6b`를 사용한다.
- 라이브 경로에는 `caption.final`을 만들지 않고 모델의 append delta를 `caption.delta`로 정규화해 발행한다.
- 모델이 출력한 공백과 문장부호도 유효한 delta로 보존한다.
- Redis Stream key는 세션마다 만들지 않고 `ai:captions:live`로 고정한다. entry의 `sessionId`로 라이브 실행을 구분한다.
- Java는 `spring-live`, Python의 실시간 Q&A 문맥 소비자는 `ai-rag-live`라는 서로 다른 consumer group을 사용한다. 두 그룹은 같은 entry를 각각 모두 받는다.
- MVP에서는 Java가 live delta 원본만 저장한다. 정제 자막은 AI-CP2-03의 2주차 후속 기능으로 완전히 분리한다.
- `XAUTOCLAIM`, retention 폭주 방어, 재연결 후 sequence 복구, VAD·overlap 최적화와 성능 수치 확정은 MVP 후속 고려 사항이다.

## 1. 기능 경계

### 목적

강사의 LiveKit microphone 오디오를 선택된 streaming STT engine에 연속 입력하고, 낮은 지연의 append delta를 Java의 실시간 자막 경로와 AI의 최근 발화 문맥 경로에 전달한다.

### Python AI 책임

- AI-CP2-01이 선택 구독한 강사 microphone track의 audio frame만 처리한다.
- 설정으로 선택한 `StreamingSttEngine` session을 열고 audio chunk를 순서대로 전달한다.
- provider 내부 event를 provider-neutral 공유 계약인 `caption.delta`로 정규화한다.
- 모델이 출력한 문자열을 고치거나 공백·문장부호를 버리지 않는다.
- 자막 전용 `sequence`를 session 안에서 단조 증가시킨다.
- `ai:captions:live`에 `XADD`하고 발행 성공 여부를 기록한다.
- 같은 stream을 독립 consumer group으로 읽어 `sessionId`별 최근 발화 rolling context를 만들 수 있다.
- 종료 요청 시 남은 모델 출력을 flush하고 `caption.stream.completed`를 마지막에 발행한다.

### Java 책임

- `spring-live` consumer group으로 모든 live entry를 소비한다.
- `sessionId`에 해당하는 FE 실시간 채널로 delta를 전달한다.
- live delta 원본과 이후 Markdown 정제본을 Java 소유 저장소에 저장한다.
- `caption.stream.completed.lastSequence`까지 저장·ACK한 뒤 LiveKit room 종료를 진행한다.

### 책임지지 않는 범위

- Spring→FE WebSocket/SSE 선택과 화면 렌더링은 Python 책임이 아니다.
- Markdown 정제 자막은 [AI-CP2-03](AI-CP2-03-refined-transcript.md)의 별도 흐름이다.
- Python은 live 자막을 DB에 영속 저장하지 않는다. refined 저장 계약은 이 문서 범위가 아니다.
- 재시작 구간 audio replay와 중복 복구는 MVP 범위가 아니다.

## 2. 트리거와 전체 흐름

```mermaid
sequenceDiagram
    participant LiveKit
    participant Agent as realtime-agent
    participant STT as Nemotron streaming ASR
    participant Redis as Redis Streams
    participant Java
    participant RAG as Python recent-context consumer

    LiveKit->>Agent: 강사 microphone audio frame
    Agent->>STT: streaming audio chunk
    STT-->>Agent: partial delta
    Agent->>Redis: XADD ai:captions:live caption.delta
    Redis-->>Java: spring-live group delivery
    Redis-->>RAG: ai-rag-live group delivery
    Java->>Java: FE 전달 + 원본 저장
    RAG->>RAG: session별 최근 발화 누적
```

같은 consumer group의 여러 consumer는 entry를 나눠 처리하지만, 서로 다른 consumer group은 같은 entry를 각각 모두 받는다. 따라서 Java와 Python Q&A 소비자는 절대 같은 group을 공유하지 않는다.

## 3. Nemotron event와 공유 이벤트

Nemotron의 `chunk`는 모델에 들어간 audio 처리 상태이고, `partial`은 모델이 해석해 새로 출력한 ASR delta다.

```json
{
  "type": "chunk",
  "session_id": "03615492da53479a906aae055aa34064",
  "seq": 136,
  "elapsed_ms": 32245,
  "index": 94,
  "input_samples": 3320,
  "processor_samples": 3320,
  "mel_frames": 32,
  "audio_end_ms": 32200
}
```

```json
{
  "type": "partial",
  "session_id": "03615492da53479a906aae055aa34064",
  "seq": 137,
  "elapsed_ms": 32320,
  "partial_seq": 42,
  "delta": " "
}
```

Provider의 `seq`는 chunk와 partial 전체에 걸친 번호라 자막 entry가 중간중간 비게 된다. 공유 계약에는 Python이 관리하는 자막 전용 `sequence`를 사용한다.

```json
{
  "eventId": "01JZ...",
  "type": "caption.delta",
  "contractVersion": "1",
  "sessionId": "ses_01J...",
  "sttSessionId": "03615492da53479a906aae055aa34064",
  "sequence": 42,
  "audioEndMs": 32200,
  "delta": " "
}
```

| 필드 | 의미 |
|---|---|
| `eventId` | 재전달 중복 제거와 추적을 위한 이벤트 ID |
| `type` | live append 이벤트는 `caption.delta` |
| `contractVersion` | payload 계약 버전 |
| `sessionId` | LiveClass의 한 번의 라이브 실행 ID. 라우팅·저장 기준 |
| `sttSessionId` | Nemotron 내부 streaming session ID. 운영 추적용 |
| `sequence` | 같은 `sessionId` 안에서 0부터 단조 증가하는 자막 delta 번호 |
| `audioEndMs` | 해당 delta가 반영한 세션 상대 audio 끝 위치 |
| `delta` | 모델이 새로 출력한 문자열. 공백과 문장부호도 보존 |

`roomName`과 `lessonId`는 dispatch와 Java의 session 매핑에 이미 있으므로 live entry의 라우팅 키로 중복 사용하지 않는다. 필요하면 관측 로그에는 포함할 수 있다.

## 4. 문장 경계와 VAD 원칙

- 실시간 화면에는 각 delta를 기다리지 않고 즉시 전달한다.
- `" "`는 약한 경계 후보, `.`, `?`, `!`, 줄바꿈은 강한 경계 후보로 본다.
- 공백이 나올 때마다 영구 segment를 만들지 않는다.
- 문장부호가 오래 나오지 않는 발화를 위해 최대 문자 수 또는 최대 audio 길이의 안전 경계를 둔다.
- VAD와 overlap 적용 여부·수치는 실제 한국어 강의 샘플 실험으로 비교한 뒤 결정한다.
- provider 자체 endpointing과 외부 VAD가 충돌할 수 있으므로 MVP에서는 Nemotron 출력 경계를 우선한다.

## 5. Redis topology와 retention

| Stream | Producer | Consumer group | 역할 |
|---|---|---|---|
| `ai:captions:live` | realtime-agent | `spring-live` | FE 전달과 Java 원본 저장 |
| `ai:captions:live` | realtime-agent | `ai-rag-live` | “방금 무슨 말 했어?”용 최근 문맥 누적 |

Q&A용 Python 소비자는 `sessionId`별 최근 30~120초 정도의 rolling context를 메모리 또는 별도 짧은 Redis 자료구조에 유지할 수 있다. 장기 원본의 권위는 Java 저장본이다.

Redis Stream은 자동 삭제되지 않는다. MVP는 기능 검증을 우선하되 stream이 무제한 증가해 Redis를 고갈시킬 수 있음을 명시적인 운영 위험으로 기록한다. 처리 완료 지점, consumer lag, 허용 장애 시간을 반영한 trim 정책과 경보는 후속 운영 과제로 도입하며 고정 `MAXLEN`만 맹목적으로 적용하지 않는다.

`XAUTOCLAIM`은 consumer group에서 어떤 consumer가 읽고 ACK하지 못한 pending entry를, 일정 시간 뒤 살아 있는 다른 consumer가 넘겨받는 Redis 명령이다. Java 인스턴스가 entry를 읽은 직후 죽는 상황의 회수에 필요하지만 idle 시간·중복 처리 정책이 함께 필요하므로 MVP 구현 범위에서는 제외하고 후속 복구 검증으로 남긴다.

## 6. 준비 상태와 강한 로깅

`STT_RUNNING`은 선택된 engine session이 audio를 받을 준비를 마친 상태다. 첫 audio, 첫 delta, 첫 Redis 발행은 서로 다른 시점으로 기록한다.

- `DISPATCH_RECEIVED`
- `METADATA_VALIDATED`
- `ROOM_CONNECTED`
- `INSTRUCTOR_FOUND`
- `MIC_SUBSCRIBED`
- `STT_SESSION_CONNECTING`
- `STT_RUNNING`
- `FIRST_AUDIO_CHUNK_SENT`
- `FIRST_DELTA_RECEIVED`
- `FIRST_DELTA_PUBLISHED`
- `FLUSH_STARTED`
- `LAST_DELTA_PUBLISHED`
- `STREAM_COMPLETED_PUBLISHED`
- `JOB_CLOSED`

공통 로그 필드는 `sessionId`, `sttSessionId`, `roomName`, `dispatchId`, `jobId`, `workerId`, `sequence`, `audioEndMs`, `correlationId`다. secret, participant token, 전체 dispatch metadata는 기록하지 않는다.

## 7. 종료와 flush

정상 종료 순서는 다음과 같다.

```text
Java: session을 ENDING으로 전환하고 Python agent에 입력 종료 요청
→ Python: 선택된 STT engine 입력 종료 및 남은 delta flush
→ Python: 모든 delta를 Redis에 XADD
→ Python: caption.stream.completed 발행
→ Java: lastSequence까지 저장·ACK 확인
→ Java: LiveKit room 삭제 및 session ENDED 전환
```

완료 이벤트는 live stream에 발행한다.

```json
{
  "eventId": "01JZ...",
  "type": "caption.stream.completed",
  "contractVersion": "1",
  "sessionId": "ses_01J...",
  "lastSequence": 428,
  "audioEndMs": 1832400,
  "reason": "SESSION_ENDED"
}
```

flush 완료를 무한정 기다리지 않는다. 제한 시간 안에 완료되지 않으면 Java는 누락 가능 범위와 timeout을 기록하고 영상·채팅·room 종료를 계속한다. 구체 timeout은 통합 측정 후 운영 설정으로 정한다.

## 8. 실패와 MVP 범위

| 상황 | MVP 동작 | 후속 고려 |
|---|---|---|
| Redis 일시 장애 | 짧은 bounded buffer에서 재시도, 초과 시 유실 범위 기록 | buffer 크기·재처리 정책 |
| Java consumer 일시 장애 | Redis retention 안에서 재소비 | `XAUTOCLAIM` pending 회수 |
| STT engine/agent 연결 종료 | 실패 로그와 자막 degraded 노출 | 과실 주체별 재연결·sequence generation |
| 중복 delivery | `eventId`로 Java가 중복 저장 방지 | 재시작 audio replay dedupe |
| VAD/overlap 품질 문제 | 기본 adapter 출력 경계 우선 | 한국어 샘플 bake-off |

MVP에서는 연결이 정상 유지된다는 전제에서 live delta 경로를 먼저 완성한다. AI 장애 중에도 영상·채팅·종료 경로는 유지한다.

## 9. 완료 조건

- [x] `caption.delta`와 `caption.stream.completed` 의미가 계약에 정해져 있다.
- [x] 고정 stream key와 Java/Python 독립 consumer group이 정해져 있다.
- [x] live 자막 원본의 영속 저장 오너가 Java로 정해져 있고 refined 흐름과 분리됐다.
- [ ] Python producer와 Java consumer가 같은 fixture를 검증하는 계약 테스트가 통과한다.
- [ ] 공백·문장부호를 포함한 engine delta가 변형 없이 전달된다.
- [ ] `sequence` 단조 증가와 `audioEndMs` 불변식 테스트가 통과한다.
- [ ] Java와 Python consumer group이 같은 entry를 각각 소비하는 통합 테스트가 통과한다.
- [ ] flush 완료 이벤트 뒤 room이 종료되는 정상 경로와 timeout 경로를 검증한다.
- [ ] MVP 구현 뒤 측정한 동시 room·하드웨어 조건, 지연·정확도 결과를 후속 기준으로 기록한다.

## 10. 추후 고려 사항

- consumer progress·lag·안전 여유를 반영한 retention과 Redis 용량 경보
- Java pending entry의 `XAUTOCLAIM` 정책
- 장애 책임 주체별 재연결 및 generation/sequence 복구
- 재시작 구간 audio replay와 중복 제거
- VAD·overlap 적용 여부와 최적값
- 최근 Q&A rolling context의 시간 범위와 저장 구조
- replica당 동시 강의실 수, 첫 delta p95, real-time factor, 정확도, backlog, publisher drain timeout의 실측 기준

## 11. 구현 중 열린 고려 사항

이 목록은 **아직 해결되지 않은 구현 판단만** 유지한다. 항목이 해결되면 다음 조건을 모두 만족한 같은 변경에서 이 표에서 제거한다.

1. 결정이 필요한 내용은 해당 canola ADR에 반영
2. 동작은 코드와 자동화 테스트로 고정
3. 완료 조건에 해당하는 검증 증거를 남김

완료 이력을 이 표에 계속 쌓지 않는다. 채택 이유는 ADR, 동작 증거는 테스트와 커밋이 보존한다.

| 상태 | 고려 사항 | 완료·제거 조건 | 정본 |
|---|---|---|---|
| OPEN | adapter session ID와 OpenAI 서버 session ID의 추적 관계 | `session.created`의 provider ID를 Redis `sttSessionId`로 연결하거나 adapter-owned ID임을 계약에서 명확히 구분 | ADR-0010, ADR-0018 |
| OPEN | `capabilities` 필드와 provider endpointing/VAD 전환 | sample rate, language, delta 방식, endpointing, model revision 계약과 registry fail-fast 테스트 | ADR-0010 |
| OPEN | audio normalizer와 segmentation의 정확한 입력·출력 경계 | 동일 PCM fixture로 provider 교체 시 입력 불변성 및 participant별 상태 격리 테스트 | ADR-0001, ADR-0010 |
| OPEN | EngineCompleted 없는 EOF, engine start/events/finish 실패 | 실패 즉시 전파, completion 미발행, engine/source 회수 테스트 | ADR-0017 |
| OPEN | engine finish와 전체 publisher drain timeout 기본값 | 설정 가능 bounded timeout 구현과 timeout 테스트; 수치는 provisional임을 설정에 표시 | ADR-0017 |
| OPEN | AudioStream consumer 실패·unsubscribe·disconnect와 listener 정리 | background 오류 전파, listener 해제, closed guard와 늦은 callback 테스트 | ADR-0017 |
| OPEN | room별 bounded Redis publisher queue/worker | 순서, 포화, 제한 retry, drain, XADD 실패 시 completion 부재 테스트 | ADR-0002, ADR-0017 |
| OPEN | cancellation과 cleanup 오류의 원인 보존 | cancellation 재전파, 첫 오류 보존, close 멱등 테스트 | ADR-0017 |
| OPEN | 기존 Nemotron wrapper의 lazy model/runtime 공유 범위 | adapter 계약 테스트와 동시 room 상태 격리 테스트; model ID/config 연결 | ADR-0010 |
| OPEN | Stub과 Nemotron 공통 contract suite 구성 | start/push/events/finish/close, delta 순서·공백·오류·취소·flush suite를 두 provider에 적용 | ADR-0010 |

## 12. 구현 메모

현재 체크아웃에는 LiveKit Agents named room job, 강사 microphone 선택 구독, 공통 PCM/VAD 경계와
`stub`, `nemotron`, `openai-realtime` adapter가 있다. provider 오류의 event stream 전파와
OpenAI `item_id` 격리는 단위 테스트로 고정했다. ADR-0002 publisher worker, bounded finish,
AudioStream 오류 전파 등 ADR-0017의 나머지 실패 lifecycle은 아직 구현되지 않았다.
