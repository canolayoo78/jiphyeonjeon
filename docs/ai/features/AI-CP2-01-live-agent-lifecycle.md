---
feature_id: "AI-CP2-01"
feature_name: "라이브 세션 dispatch와 방별 realtime-agent 수명주기"
services:
  - "realtime-agent"
milestone: "CP2"
status: "mvp-ready"
owner: "AI"
last_updated: "2026-07-21"
triggers:
  - "Spring → LiveKit AgentDispatchService 명시 dispatch (canola ADR-0011 채택)"
contracts:
  - "../../CONTRACT.md §3-3, §3-5"
  - "../AI-BACKEND-INTEGRATION.md §3-4, §3-5"
related_decisions:
  - "ADR-0011"
  - "ADR-0013"
  - "canola ADR-0011"
  - "canola ADR-0012"
  - "canola ADR-0015"
---

# 라이브 세션 dispatch와 방별 realtime-agent 수명주기

> 기능 목록: [README.md](../README.md) · 공유 계약: [CONTRACT.md §3-5](../../CONTRACT.md#3-5-spring--livekit--realtime-agent-명시-dispatch) · 상세 연동: [AI-BACKEND-INTEGRATION.md §3-4](../AI-BACKEND-INTEGRATION.md#3-4-라이브-agent-명시-dispatch) · 참고 흐름: [LiveKit named-agent dispatch](../references/LIVEKIT-NAMED-AGENT-DISPATCH-FLOW.md) · 결정: [canola ADR-0011](../../decisions/canola/0011-live-agent-dispatch-lifecycle.md)

> **문서 상태:** MVP 구현 기준이다. 시작 권위와 explicit dispatch는 canola ADR-0011, 상태 callback과 `sessionId` 단일 실행 방어는 canola ADR-0015를 따른다. 강사 재입장 유예와 crash 자동 복구는 후속 운영 과제다.

## 0. 먼저 읽을 결론

1. **`lessonId`와 `sessionId`는 수명이 다르다.** 하나의 lesson에서 라이브 수업은 여러 번 열릴 수 있다. `lessonId`는 강의 내용과 자료의 범위이고, `sessionId`는 그중 한 번 실제로 진행된 라이브 실행의 ID다.
2. **`LIVEKIT_URL`은 방마다 바뀌는 값이 아니다.** 개발·스테이징·운영 환경별 LiveKit 서버의 고정 WebSocket endpoint다. 이미 알고 있는 서버 URL이면 충분하고, 방은 별도 `roomName`으로 선택한다.
3. **`agentName`은 job을 어느 종류의 agent에 보낼지 정하는 dispatch name이다.** 방 이름, worker 인스턴스 ID, job ID, 화면에 보이는 participant 이름이 아니다.
4. **dispatch metadata는 Spring이 LiveKit에 `CreateDispatch`를 요청할 때 함께 넣는 문자열이다.** LiveKit는 내용을 해석하지 않고 선택한 Python job의 `ctx.job.metadata`로 그대로 전달한다.
5. **LiveKit Agents는 사용 가능한 agent server에 job을 할당할 수 있다.** 단, 이미 우리가 실행해 둔 agent server pool 안에서 고른다. self-host 환경의 VM·Pod·GPU worker 생성과 autoscaling은 우리 배포 인프라 책임이다.
6. **`AutoSubscribe.AUDIO_ONLY`는 강사만 골라 주지 않는다.** 강사 마이크만 받으려면 `AutoSubscribe.SUBSCRIBE_NONE`으로 접속한 뒤, 신뢰 가능한 강사 identity와 microphone source가 모두 일치하는 track만 명시적으로 구독한다.

### 채택한 한 줄 흐름

`Spring이 라이브 시작 확정 → LiveKit AgentDispatchService에 명시 dispatch → LiveKit가 실행 중인 realtime-agent 하나에 job 할당 → Python이 해당 room에 입장 → 강사 microphone track만 구독`

기존 초안의 `POST /internal/v1/live-sessions` 방식은 canola ADR-0011에서 기각했다. Spring이 이미 LiveKit room·token·Egress를 관리하므로 LiveKit에 직접 dispatch하고, Python `ai-api`에는 별도 접수 endpoint를 만들지 않는다.

---

## 1. 기능 경계

### 목적

Spring이 시작한 라이브 세션마다 방 단위 `realtime-agent` job을 하나만 활성화하고, 그 job이 올바른 LiveKit room에서 **강사의 마이크 오디오만** STT 파이프라인으로 전달하게 한다.

이 문서의 완료 지점은 첫 자막 생성이 아니다. 다음 단계까지를 다룬다.

- 올바른 agent 종류에 dispatch가 생성됨
- Python job이 dispatch metadata를 검증함
- job이 지정된 room에 연결됨
- 신뢰 가능한 강사 participant를 식별함
- 강사의 microphone track만 실제 구독함
- 종료·재연결·오류 상황에서 방별 자원을 정리함

오디오 frame 이후의 VAD, STT, Redis 자막 발행은 [AI-CP2-02](AI-CP2-02-live-caption-streaming.md)의 책임이다.

### Python AI 책임

- LiveKit Agents의 job entrypoint를 실행하고 방별 상태를 격리한다.
- dispatch metadata의 JSON 형식, 필수 필드, `contractVersion`을 검증한다.
- room 연결 전에는 dispatch job의 `ctx.job.room.name`을 authoritative 할당값으로 검증하고, 연결 후 `ctx.room.name`과 일치하는지 확인한다. `sessionId ↔ roomName` 업무 매핑은 Spring이 보장한다.
- 강사 participant와 microphone publication을 식별하고 선택 구독한다.
- room 연결, track 구독, 일시 단절, 종료와 자원 정리를 관리한다.
- `sessionId`, `dispatchId`, `jobId`, `workerId`를 연결해 관측 가능하게 기록한다.
- 중복 job이 감지되면 자막을 이중 발행하지 않도록 실패 안전하게 중단하거나 공유 잠금 정책을 따른다.

### Spring 책임

- 사용자 인증, 강사 권한, 라이브 시작 가능 여부를 검증한다.
- `sessionId`와 `lessonId`의 존재 및 소속 관계를 core DB에서 검증한다.
- `sessionId ↔ roomName ↔ instructorIdentity` 매핑을 신뢰 가능한 서버 데이터로 만든다.
- LiveKit room·participant token·Egress와 agent dispatch 시작 요청을 소유한다.
- 같은 세션의 중복 시작 요청이 여러 dispatch를 만들지 않도록 멱등성을 보장한다.
- AI가 준비되지 않아도 영상·채팅 경로는 정상 제공하고 AI degraded 상태를 노출한다.

### LiveKit 책임

- agent server 등록과 가용성 정보를 관리한다.
- `agentName`이 일치하는 사용 가능한 agent server에 job 요청을 전달한다.
- 선택된 agent job에 room 정보와 opaque metadata를 전달한다.
- room의 participant·publication·track 상태와 SDK event를 전달한다.

### 이 기능이 책임지지 않는 범위

- LiveKit 인프라, agent server Pod/VM/GPU replica의 생성과 autoscaling
- 사용자 입장 token 발급, 영상 송수신, 채팅, Egress 녹화
- `core` 스키마 직접 조회·수정
- STT 모델 선택과 음성 인식 결과 생성
- FE에 자막을 전송하는 Spring WebSocket 경로

---

## 2. 식별자와 용어

### `lessonId`와 `sessionId`의 차이

| 식별자 | 가리키는 대상 | 수명 | 이 기능에서 쓰는 이유 |
|---|---|---|---|
| `lessonId` | 강좌 안의 강의 단위. PPTX, 용어, RAG 검색 범위가 연결되는 내용 축 | 강의가 존재하는 동안 유지 | 자막과 후속 RAG 결과가 어느 강의 내용에 속하는지 연결 |
| `sessionId` | 특정 날짜·시간에 실제로 열린 한 번의 라이브 수업 실행 | 라이브 시작부터 종료 및 다시보기 보존 기간 | 자막, 세션 시계, 녹화, 채팅과 agent job을 다른 실행과 분리 |
| `roomName` | LiveKit가 room을 찾을 때 사용하는 외부 이름 | 보통 한 session 동안 | dispatch 대상 room 지정 및 Python의 실제 연결 room 검증 |
| `roomSid` | LiveKit가 생성하는 room 내부 고유 ID | LiveKit room instance 동안 | 운영 추적용. dispatch 전에 미리 알 필요는 없음 |

예를 들어 같은 lesson을 월요일에 한 번, 장애로 화요일에 다시 진행하면 `lessonId`는 같지만 `sessionId`와 `roomName`은 달라진다.

```text
lessonId = 22222222-2222-4222-8222-222222222222
├─ sessionId = session-A → roomName = live-session-A → dispatch/job A
└─ sessionId = session-B → roomName = live-session-B → dispatch/job B
```

따라서 원래 문장의 “`sessionId`, `lessonId`, LiveKit room 식별자를 검증한다”는 다음처럼 나눠 이해해야 한다.

- Spring: 세 ID가 실제로 존재하고 서로 올바르게 연결됐는지 검증
- Python: 전달 형식과 필수값, contract version, 할당받은 room과 전달 정보의 일관성 검증
- LiveKit: room과 dispatch·job의 기술적 연결 관리

Python이 Spring의 `core` DB를 직접 읽지 않는 이상, lesson 존재 여부나 session 소속 관계를 독자적으로 검증할 수 없고 그렇게 해서도 안 된다.

### LiveKit Agents 용어

| 용어 | 의미 | 변동 단위 | 혼동하면 안 되는 값 |
|---|---|---|---|
| `LIVEKIT_URL` | LiveKit 서버/프로젝트의 WebSocket endpoint | 환경 또는 LiveKit 배포 | `roomName` |
| `agentName` | 명시 dispatch가 agent 종류를 찾는 dispatch name | 배포 설정 | worker ID, job ID, participant 표시 이름 |
| agent server | 우리가 미리 실행하는 장기 실행 Python 프로세스. LiveKit에 등록하고 job을 기다림 | replica/process | 방별 job |
| worker pool | 같은 `agentName`으로 등록된 실행 중 agent server들의 집합 | 배포 replica 집합 | Kubernetes node pool 자체 |
| dispatch | 특정 agent 종류를 특정 room에 배정해 달라는 명령 | 시작 요청 1회 | 실행 중 job |
| `dispatchId` | LiveKit가 생성한 dispatch 식별자 | dispatch마다 | `sessionId` |
| job | 선택된 agent server가 한 room을 위해 실행하는 작업 | dispatch 실행마다 | agent server 프로세스 |
| `jobId` | LiveKit가 생성한 job 식별자 | job마다 | `dispatchId` |
| `workerId` | 해당 job을 실제 수락한 agent server 식별자 | agent server replica마다 | `agentName` |
| `instructorIdentity` | Spring이 LiveKit token에 넣은 강사 participant identity | participant/session 규칙 | 변경 가능한 display name |

---

## 3. 고정 설정과 세션별 입력

### `LIVEKIT_URL`은 언제 바뀌는가

`LIVEKIT_URL`은 LiveKit signal server의 WebSocket URL이다.

```dotenv
# 로컬 예시
LIVEKIT_URL=ws://localhost:7880

# 운영 self-host 예시
LIVEKIT_URL=wss://livekit.example.com
```

이 값은 방마다 바뀌지 않는다. 다음 경우에만 설정이 달라진다.

- local, development, staging, production처럼 연결할 LiveKit 환경이 바뀜
- self-host LiveKit의 공개 domain 또는 reverse proxy/LB endpoint가 바뀜
- 다른 LiveKit cluster/project로 이관함

LiveKit 뒤쪽 server node가 교체돼도 안정적인 domain/LB endpoint를 유지한다면 `LIVEKIT_URL`은 바뀌지 않는다. 즉 **사전에 알고 있는 서버 URL이면 충분하며**, 매 세션 요청에는 `roomName`만 전달하면 된다.

### 프로세스 설정

| 설정 | 위치 | 설명 |
|---|---|---|
| `LIVEKIT_URL` | Spring과 realtime-agent의 환경별 secret/config | 두 서비스가 같은 LiveKit 환경을 바라보게 하는 endpoint |
| `LIVEKIT_API_KEY` | secret | agent 등록 및 server API 인증 |
| `LIVEKIT_API_SECRET` | secret | 절대 dispatch metadata나 로그에 넣지 않음 |
| `STT_AGENT_NAME` | Spring과 realtime-agent의 일반 config | 예: `liveclass-realtime-stt`. 양쪽 값이 반드시 같아야 함 |

API key/secret은 회전할 수 있지만 이것도 **세션 payload가 아니라 배포 설정**이다. 컨테이너 이미지나 Git에 넣지 않고 런타임 secret으로 주입한다.

Spring과 realtime-agent가 같은 key/secret 문자열을 공유해야 한다는 뜻은 아니다. 같은 LiveKit 환경에서 각각 유효한 service credential을 사용할 수 있으며, key 분리 여부는 운영 보안 정책으로 정한다. 두 서비스가 반드시 공유해야 하는 것은 session별 payload가 아니라 **대상 LiveKit 환경과 dispatch name에 대한 합의**다.

### 세션별 dispatch 입력

| 값 | 전달 위치 | 예시 |
|---|---|---|
| `roomName` | `CreateDispatch.room` | `live-session-550e8400` |
| `agentName` | `CreateDispatch.agentName` | `liveclass-realtime-stt` |
| `sessionId` | dispatch metadata JSON | `550e8400-e29b-41d4-a716-446655440000` |
| `lessonId` | dispatch metadata JSON | `22222222-2222-4222-8222-222222222222` |
| `instructorIdentity` | dispatch metadata JSON | `instructor:user-42` |
| `correlationId` | dispatch metadata JSON | Spring 시작 요청 추적 ID |
| `contractVersion` | dispatch metadata JSON | `1` |

---

## 4. 권장 시작 방식: Spring의 명시 dispatch

### 왜 명시 dispatch인가

LiveKit의 명시 dispatch는 다음을 한 요청에서 표현한다.

- 어느 room에 보낼지: `room`
- 어느 종류의 agent에 보낼지: `agentName`
- 그 job만 알아야 하는 업무 식별자: `metadata`

LiveKit automatic dispatch도 가능하지만 모든 새 room에 agent를 보내며 job metadata를 실을 수 없다. LiveClass AI처럼 일부 room과 특정 session context를 구분해야 하는 서비스에는 맞지 않는다.

### 전체 흐름

```mermaid
sequenceDiagram
    participant AgentA as realtime-agent replica A
    participant AgentB as realtime-agent replica B
    participant LiveKit
    participant Spring
    participant Room as LiveKit room

    AgentA->>LiveKit: agentName으로 agent server 등록
    AgentB->>LiveKit: 같은 agentName으로 agent server 등록
    Note over AgentA,AgentB: 실행 중인 두 replica가 worker pool을 구성

    Spring->>Spring: 권한·session/lesson/room 관계·멱등성 검증
    Spring->>LiveKit: CreateDispatch(room, agentName, metadata)
    LiveKit-->>Spring: dispatchId와 dispatch 상태
    LiveKit->>AgentB: 사용 가능한 replica에 job request 할당
    AgentB-->>LiveKit: job accept (기본 자동, on_request로 제어 가능)
    AgentB->>LiveKit: entrypoint 실행 및 room 연결
    LiveKit-->>AgentB: participant/publication/track event
    AgentB->>Room: 강사 microphone track만 subscribe

    Note over Spring,AgentB: dispatch 응답과 job routing의 선후는 계약하지 않음
    Note over Spring,AgentB: dispatch 생성 성공과 microphone 구독 완료는 서로 다른 상태
```

### LiveKit가 실제로 해 주는 것

- 실행 중 agent server가 LiveKit에 등록하고 대기한다.
- agent server는 자신의 가용성·capacity 정보를 LiveKit와 교환한다.
- dispatch가 오면 LiveKit가 `agentName`이 일치하고 가용성·capacity 조건을 만족하는 agent server 하나를 선택해 job을 단일 할당한다. 구체 선택 알고리즘과 선택 순서는 LiveKit 버전의 구현 세부이므로 애플리케이션 계약으로 의존하지 않는다.
- 선택된 server가 제한 시간 안에 job을 수락하지 않으면 다른 available server로 보낼 수 있다.
- 선택된 agent server는 방별 job을 별도 process로 실행할 수 있다.
- 같은 agent server가 capacity 범위에서 여러 room job을 동시에 처리할 수 있다.

### LiveKit가 해 주지 않는 것

- self-host 환경에서 agent server container, Kubernetes Pod, VM, GPU instance를 생성하지 않는다.
- 우리가 필요한 replica 수를 자동 결정하거나 Kubernetes HPA를 대신하지 않는다.
- STT provider 장애, Redis 중복 발행, 세션 업무 상태를 해결하지 않는다.
- 서로 다른 `agentName`을 자동으로 호환하거나 잘못된 이름을 추측하지 않는다.

따라서 “LiveKit가 worker에 job을 할당한다”는 표현은 **우리가 이미 띄워 LiveKit에 등록한 agent server pool 안에서 하나를 고른다**는 뜻이다.

---

## 5. `agentName`의 의미

공식 용어로는 dispatch name이다. Python 등록값과 Spring dispatch 값이 정확히 같아야 한다.

```python
@server.rtc_session(agent_name="liveclass-realtime-stt")
async def entrypoint(ctx: JobContext):
    ...
```

Spring은 같은 값을 사용한다.

```kotlin
// LiveKit Kotlin/Java server SDK의 개념 예시다.
api.agentDispatch.createDispatch(
    room = roomName,
    agentName = "liveclass-realtime-stt",
    metadata = metadataJson,
)
```

`agentName`은 다음 값이 아니다.

- `roomName`: 수업 방 이름
- `sessionId`: 우리 도메인의 라이브 실행 ID
- `workerId`: 선택된 agent server replica ID
- `jobId`: 한 번 실행되는 job ID
- participant `name`: 화면에 보이는 agent 표시 이름
- participant `identity`: room 안의 agent participant identity

같은 `agentName`으로 replica를 여러 개 실행하면 그 replica들이 같은 종류의 job을 받을 수 있는 pool이 된다. 이름을 바꿀 때는 Python 배포와 Spring 설정을 함께 바꾸지 않으면 dispatch 대상이 사라진다.

> `agent_name`은 LiveKit Python SDK가 정한 snake_case 옵션명이다. 우리 API·이벤트 JSON의 camelCase 규칙과 충돌하는 것이 아니다. Spring 쪽 dispatch model은 `agentName`, 우리 metadata JSON은 `sessionId`처럼 camelCase를 쓴다.

---

## 6. dispatch metadata는 어디에 실어 보내는가

### 전달 경로

```text
Spring
  └─ LiveKit AgentDispatchService.CreateDispatch
       ├─ room: "live-session-..."
       ├─ agentName: "liveclass-realtime-stt"
       └─ metadata: "{...JSON 문자열...}"
             ↓ LiveKit는 내용을 해석하지 않고 전달
          선택된 Python job
             └─ ctx.job.metadata
```

즉 metadata는 다음 중 어느 것도 아니다.

- Spring이 Python FastAPI endpoint에 보내는 HTTP body
- LiveKit room 전체에 공유하는 room metadata
- 강사 participant에 붙이는 participant attributes
- 사용자의 브라우저가 보내는 임의 데이터

Spring이 **LiveKit에 agent dispatch를 만들 때** `CreateDispatch.metadata` 필드에 넣는다. 필드 자체는 문자열이며, 구조화가 필요하므로 JSON 문자열로 인코딩한다. LiveKit는 opaque 값으로 취급하고 선택된 job에 그대로 넘긴다.

### 권장 metadata

```json
{
  "contractVersion": "1",
  "sessionId": "550e8400-e29b-41d4-a716-446655440000",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "instructorIdentity": "instructor:user-42",
  "correlationId": "01JZ..."
}
```

| 필드 | 필수 | 의미 | 검증 주체 |
|---|---|---|---|
| `contractVersion` | 예 | metadata schema 버전 | Python |
| `sessionId` | 예 | 한 번의 라이브 실행과 멱등성 기준 | Spring 존재·관계 검증, Python 형식 검증 |
| `lessonId` | 예 | UUID 문자열인 강의 자료/RAG 범위 | Spring 존재·관계 검증, Python UUID 형식 검증 |
| `instructorIdentity` | 예 | 구독할 강사 participant의 신뢰 가능한 identity | Spring 발급, Python 일치 검사 |
| `correlationId` | 예 | Spring 시작 요청부터 Python job까지 연결하는 추적 ID | 양쪽 |

`roomName`은 dispatch의 `room` 필드에 이미 있으므로 metadata에 중복하지 않는 것을 기본으로 한다. Python은 연결 전에 `ctx.job.room.name`으로 할당값을 확인하고, 연결 후 `ctx.room.name`과 일치하는지 검증한다.

LiveKit의 공식 metadata 최대치는 512 KiB지만 이곳에는 작은 업무 식별자만 넣는다. 강의 자료, token, API secret, 긴 prompt, 개인정보 원문을 넣지 않는다. 큰 데이터가 필요하면 ID만 보내고 소유 서비스에서 조회한다.

### Python 수신 예시

```python
import json
from uuid import UUID

@server.rtc_session(agent_name="liveclass-realtime-stt")
async def entrypoint(ctx: JobContext):
    metadata = json.loads(ctx.job.metadata)

    session_id = metadata["sessionId"]
    lesson_id = UUID(metadata["lessonId"])
    instructor_identity = metadata["instructorIdentity"]
    correlation_id = metadata["correlationId"]
```

파싱 오류나 지원하지 않는 `contractVersion`은 재시도로 해결되지 않는 입력 오류다. room에 연결해 잘못된 자막을 만들기 전에 job을 실패시킨다.

---

## 7. 검증 책임

| 검증 항목 | Spring | LiveKit | Python realtime-agent |
|---|---|---|---|
| 요청자가 강사이며 세션을 시작할 권한이 있는가 | **검증** | 모름 | 신뢰 |
| `sessionId`가 core DB에 존재하는가 | **검증** | 모름 | 직접 조회하지 않음 |
| `sessionId`가 `lessonId`에 속하는가 | **검증** | 모름 | 직접 조회하지 않음 |
| `roomName`이 해당 session에 배정됐는가 | **검증** | 이름만 사용 | 연결 전 `ctx.job.room.name`, 연결 후 `ctx.room.name` 일치 검증 |
| dispatch 요청이 인증됐는가 | server credential 사용 | **검증** | 해당 없음 |
| `agentName`과 등록 agent가 일치하는가 | 올바른 이름 전송 | **routing** | 같은 이름으로 등록 |
| metadata가 JSON이고 필수 필드가 있는가 | 생성·직렬화 | opaque 전달 | **검증** |
| metadata schema version을 지원하는가 | 지원 버전 전송 | 모름 | **검증** |
| 강사 participant가 실제 room에 들어왔는가 | token 발급 | room state 관리 | **identity 일치 확인** |
| 구독 대상이 audio이면서 microphone source인가 | 해당 없음 | publication 정보 제공 | **검증 후 구독** |

Python이 core DB를 조회하지 않으므로 “`sessionId`와 `lessonId`를 검증한다”라는 문장만 쓰면 오해가 생긴다. 정확한 표현은 **Spring이 도메인 관계를 검증하고, Python은 전달 계약과 실제 LiveKit room/participant/track의 일관성을 검증한다**이다.

### room 존재에 관한 주의

LiveKit AgentDispatchService는 대상 room이 없으면 dispatch 시 room을 자동 생성할 수 있다. 그러나 LiveClass AI 아키텍처에서 room 생성과 업무 상태의 소유자는 Spring이다.

따라서 “dispatch가 성공했으니 Spring이 만든 올바른 room이다”라고 간주하면 안 된다. Spring은 먼저 session과 room 매핑을 확정하고 정확한 `roomName`으로 dispatch해야 한다. 잘못된 이름으로 새 room이 만들어지는 상황을 통합 테스트에서 잡는다.

---

## 8. 강사 마이크만 선택 구독

### 필요한 방 정보

Python이 room에 입장하고 강사 오디오만 고르려면 최소한 다음이 필요하다.

| 정보 | 출처 | 용도 |
|---|---|---|
| `LIVEKIT_URL`과 credential | 배포 환경 | agent server가 LiveKit에 등록하고 job room에 연결 |
| `roomName` | dispatch의 `room` | 연결 전 `ctx.job.room.name`으로 할당값 확인, 연결 후 `ctx.room.name`과 대조 |
| `instructorIdentity` | Spring이 만든 dispatch metadata | 여러 participant 중 강사를 식별 |
| publication `kind` | LiveKit SDK | audio인지 확인 |
| publication `source` | LiveKit SDK | microphone인지 확인하고 screen-share audio 제외 |

`roomSid`, track SID, 강사 track SID는 사전에 알 필요가 없다. agent가 room에 연결한 뒤 LiveKit SDK가 알려 준다.

### 왜 `AUDIO_ONLY`로 부족한가

`AutoSubscribe.AUDIO_ONLY`는 video를 제외하고 audio publication을 자동 구독하는 옵션이다. participant identity나 audio source까지 강사 microphone으로 제한하지 않는다. 학생 마이크나 screen-share audio도 들어올 수 있으므로 요구사항과 다르다.

강사 마이크만 받을 때의 규칙은 다음과 같다.

1. room event listener를 연결 전에 등록한다.
2. `AutoSubscribe.SUBSCRIBE_NONE`으로 room에 연결한다.
3. participant identity가 `instructorIdentity`와 같은지 확인한다.
4. publication kind가 audio인지 확인한다.
5. publication source가 microphone인지 확인한다.
6. 모두 맞을 때만 `publication.set_subscribed(True)`를 호출한다.
7. 접속 뒤 새로 발행되는 track과 접속 전에 이미 발행된 track을 모두 처리한다.
8. `track_subscribed`에서 실제 media track을 받아 `rtc.AudioStream`으로 frame을 읽는다.

### Python SDK 개념 예시

의존성을 고정한 뒤 실제 SDK 버전의 type signature로 계약 테스트해야 한다. 핵심 알고리즘은 다음과 같다.

```python
import asyncio
import json

from livekit import rtc
from livekit.agents import AutoSubscribe, JobContext


@server.rtc_session(agent_name="liveclass-realtime-stt")
async def entrypoint(ctx: JobContext):
    metadata = json.loads(ctx.job.metadata)
    instructor_identity = metadata["instructorIdentity"]
    room = ctx.room
    audio_tasks: dict[str, asyncio.Task] = {}

    def is_instructor_microphone(publication, participant) -> bool:
        return (
            participant.identity == instructor_identity
            and publication.kind == rtc.TrackKind.KIND_AUDIO
            and publication.source == rtc.TrackSource.SOURCE_MICROPHONE
        )

    def subscribe_if_target(publication, participant) -> None:
        if is_instructor_microphone(publication, participant):
            publication.set_subscribed(True)

    async def consume_audio(track: rtc.RemoteAudioTrack) -> None:
        stream = rtc.AudioStream(track)
        try:
            async for event in stream:
                await send_frame_to_stt(event.frame)
        finally:
            await stream.aclose()

    @room.on("track_published")
    def on_track_published(publication, participant) -> None:
        # agent 연결 뒤 발행되는 track
        subscribe_if_target(publication, participant)

    @room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant) -> None:
        if not is_instructor_microphone(publication, participant):
            return
        audio_tasks[track.sid] = asyncio.create_task(consume_audio(track))

    await ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)

    # agent 연결 전에 이미 room에 있던 participant와 publication
    for participant in room.remote_participants.values():
        for publication in participant.track_publications.values():
            subscribe_if_target(publication, participant)
```

실제 구현에서는 다음 정리 동작도 필요하다.

- `track_unpublished`: 해당 track의 AudioStream과 task 종료
- `participant_disconnected`: 강사 task 정리 후 재입장 유예 상태로 전환
- room `disconnected`: 남은 task 취소, buffer flush 정책 실행
- 동일 track event 중복: track SID 기준으로 consumer를 하나만 유지
- 강사 재입장: 같은 신뢰 identity의 새 microphone publication을 다시 구독

### 강사 식별 규칙

participant의 display `name`은 바뀔 수 있으므로 판별 기준으로 쓰지 않는다. Spring이 서명한 LiveKit token의 participant identity 또는 서버가 관리하는 participant attribute를 사용한다.

MVP 권장안은 metadata의 `instructorIdentity`와 `participant.identity`를 정확히 비교하는 것이다. role attribute도 사용할 수 있지만, 누가 attribute를 설정할 수 있는지까지 권한을 통제해야 한다.

---

## 9. 접수, 준비, 실행 상태는 서로 다르다

아래의 `JS_PENDING`, `JS_RUNNING`, `JS_SUCCESS`, `JS_FAILED`는 LiveKit의 공식 `JobStatus`다. `ROOM_CONNECTED`부터 `STOPPING`까지는 우리 서비스가 추가로 관측할 내부 lifecycle 이름이다.

| 상태 | 의미 | 관측 근거 |
|---|---|---|
| `DISPATCH_REQUESTED` | Spring이 LiveKit에 요청을 시작함 | Spring log/state |
| `DISPATCH_CREATED` | LiveKit가 dispatch를 만들고 `dispatchId`를 반환함 | CreateDispatch response |
| `JS_PENDING` | dispatch에 job이 생겼지만 실행 전 | AgentDispatch job state |
| `JS_RUNNING` | agent server가 job을 수락해 실행 중 | AgentDispatch job state/agent log |
| `ROOM_CONNECTED` | Python job이 해당 room에 연결됨 | Python SDK state |
| `WAITING_INSTRUCTOR` | room에는 연결했으나 강사 participant 또는 mic가 없음 | Python lifecycle state |
| `MIC_SUBSCRIBED` | 강사 microphone의 실제 `track_subscribed`가 발생함 | Python SDK event |
| `STT_RUNNING` | audio frame을 STT에 전달하기 시작함 | AI-CP2-02 metric/state |
| `STOPPING` | 종료 신호를 받고 buffer와 자원을 정리 중 | Python lifecycle state |
| `JS_SUCCESS` | job과 media consumer가 정상 종료됨 | LiveKit job state |
| `JS_FAILED` | 복구하지 못한 오류로 종료됨 | LiveKit job state와 error |

Spring이 `CreateDispatch` 응답을 받았다는 것은 **자막 준비 완료가 아니다**. Python agent는 `ROOM_CONNECTED`, `WAITING_INSTRUCTOR`, `MIC_SUBSCRIBED`, `STT_RUNNING`, `STOPPING`, `SUCCEEDED`, `FAILED`를 동일한 서명 HTTP callback envelope로 Spring에 알린다. 시작은 계속 LiveKit explicit dispatch가 담당하며 callback은 역방향 상태 보고일 뿐 새 job을 시작하지 않는다.

HTTP callback은 LiveKit job에 배정된 뒤에도 가능하다. agent process가 Spring의 내부 callback URL에 일반적인 server-to-server HTTP 요청을 보내면 되며 LiveKit signaling 경로를 거칠 필요가 없다. Redis는 고빈도 자막 data plane에 유지하고, LiveKit participant 상태는 사용자 입퇴장만 표현하므로 STT 준비·실패 원인의 정본으로 사용하지 않는다.

---

## 10. 멱등성과 단일 job 보장

### 기준 ID

업무 멱등성 기준은 `sessionId + agentName`이다. 같은 라이브 세션의 STT agent는 하나만 활성화되어야 한다.

LiveKit가 보장하는 범위를 정확히 구분한다.

- 하나의 room-type dispatch 안에는 동시에 job이 최대 하나다.
- 그러나 같은 room에 `CreateDispatch`를 여러 번 호출해 서로 다른 dispatch를 여러 개 만들 가능성은 별개다.
- 따라서 “LiveKit가 알아서 session당 agent 하나를 보장한다”고 가정하면 안 된다.

### 현재 권장 규칙

1. Spring의 라이브 시작 상태 전이를 DB transaction/lock으로 멱등하게 만든다.
2. `sessionId + agentName`당 하나의 `dispatchId`만 저장한다.
3. 네트워크 timeout으로 CreateDispatch 응답을 잃으면 무조건 다시 생성하기 전에 room의 dispatch 목록을 조회해 기존 dispatch를 복구한다.
4. 같은 `sessionId`인데 room이나 lesson이 다르면 자동 교체하지 않고 충돌로 처리한다.
5. Python은 시작 시 앱 Redis에서 `agent:session:{sessionId}` lease를 `SET NX EX`로 획득한다. 값은 `jobId`로 두고 실행 중 주기적으로 만료를 갱신한다.
6. lease를 얻지 못한 후발 job은 자막을 발행하지 않고 `DUPLICATE_SESSION` 실패 상태를 callback한 뒤 종료한다. 정상 종료 시에는 값이 자기 `jobId`와 같은 경우에만 lease를 해제한다.
7. Redis 자막 발행은 session-global `sequence`와 `eventId`로 중복을 식별한다. 세부 규칙은 AI-CP2-02에서 정의한다.

Python 프로세스 메모리의 `dict`만으로는 여러 replica 사이의 단일 job을 보장할 수 없으므로 앱 Redis lease를 MVP의 2차 방어로 채택한다. Spring DB의 dispatch 멱등성이 1차 방어이며 Redis lease는 잘못된 중복 dispatch가 실제 이중 자막으로 이어지는 것을 막는다. lease 만료·프로세스 중단 경합과 reconciler는 crash 복구 단계에서 추가 검증한다.

---

## 11. Java 통지, LiveKit 통지, webhook의 차이

질문의 답은 “둘 다 가능하지만 역할이 다르다”이다.

| 방식 | 누가 누구에게 알리는가 | 전달 내용 | 권장 역할 |
|---|---|---|---|
| Spring 명시 dispatch | Spring → LiveKit → 선택된 agent server | room, agentName, job metadata | **주 시작 명령** |
| LiveKit Agents job request | LiveKit → Python agent server | 할당된 room과 job context | Python이 실제 일을 시작하는 내부 통지 |
| LiveKit SDK room event | LiveKit room → 연결된 Python job | participant/track publish·subscribe·disconnect | **미디어 readiness와 수명주기 처리** |
| LiveKit webhook | LiveKit → 설정한 Java 또는 Python HTTP endpoint | room/participant/track/egress 사건 | 운영 동기화·감사·보조 신호 |
| Agent lifecycle callback | 선택된 Python job → Spring 내부 HTTP | readiness·정상 종료·실패를 동일 envelope로 보고 | **AI 상태 보고 정본** |
| Spring → Python FastAPI | Spring → 별도 AI control endpoint | session 시작 payload | canola ADR-0011에서 기각 |
| automatic dispatch | 새 room → 이름 없는 기본 agent | 모든 새 room, job metadata 없음 | 단순 prototype 외에는 사용하지 않음 |

### 권장 조합

- 업무 결정: Spring이 “이 session에 STT가 필요하다”고 결정
- job 시작: Spring이 LiveKit에 명시 dispatch
- worker 선택: LiveKit가 등록된 agent server 중 하나에 job 할당
- 강사 mic 준비 감지: Python job이 LiveKit SDK event로 감지
- AI 상태 보고: Python job이 감지한 lifecycle을 서명 HTTP callback으로 Spring에 전달
- room/egress 운영 동기화: 필요하면 webhook을 Spring에서 수신

webhook은 HTTP push이므로 재시도는 있지만 전달 보장이 없다. 따라서 “webhook 하나가 와야만 STT job을 시작한다”를 유일한 경로로 만들지 않는다. 중복 처리와 상태 재조회가 가능한 보조 신호로 사용한다.

webhook을 Python에서 직접 받으려면 서명 검증을 수행하는 별도 HTTP endpoint를 노출해야 한다. webhook은 특정 room job process에 직접 전달되는 메시지가 아니므로, LiveKit Agents의 job request나 room SDK event를 대체하지 않는다.

또한 `room_started` webhook은 room 생성 API 호출 시점이 아니라 빈 room에 첫 participant가 들어온 시점에 발생한다. “Spring이 room을 만들었다”와 같은 사건으로 보면 안 된다.

---

## 12. 종료와 복구

### 정상 종료

기본 job 종료 조건과 제품의 session 종료 조건을 구분한다.

- 강사 FE의 `POST /live-sessions/{sessionId}/end`를 받은 Spring이 업무 상태를 `ENDING`으로 바꾸고 Python agent에 입력 종료를 요청한다.
- Python은 신규 audio를 차단하고 선택된 STT engine의 남은 delta를 Redis에 flush한 뒤 `caption.stream.completed`를 발행한다.
- Java가 `lastSequence`까지 저장·ACK한 것을 확인한 다음 Egress 종료 처리와 LiveKit `DeleteRoom`을 수행한다.
- bounded flush timeout을 넘으면 누락 가능 범위를 기록하고 room 종료를 계속한다. `DeleteRoom` 성공 또는 room 부재 확인 뒤 Spring이 `ENDED`로 전이하며 webhook만 기다리지 않는다.
- LiveKit Agents job은 기본적으로 일반 participant들이 room을 떠나면 종료된다.
- 정상 경로에서 room disconnect는 Python의 flush 완료 뒤 연결·자원을 정리하는 신호다.
- 비정상 room disconnect에서는 가능한 범위만 flush하고 누락 가능 구간을 기록한다.
- LiveKit의 `room_finished`와 `egress_ended` webhook은 Spring의 확인·재조정용이며 코어 종료의 유일한 조건이 아니다.
- 강사만 나가고 학생이 남아 있으면 room 자체는 유지될 수 있다. MVP는 session 종료 명령이 오기 전까지 `WAITING_INSTRUCTOR`로 유지한다. 별도 재입장 timeout은 혹시 모를 운영 상황을 위한 후속 설정으로 남긴다.
- 종료 시 새 audio frame 수신을 막고 STT buffer를 flush한 뒤 AudioStream, background task, Redis/model connection을 정리한다.
- 종료 처리는 여러 번 호출돼도 같은 결과가 되도록 멱등해야 한다.

### self-host 환경의 재시작 주의

AgentDispatchService의 `restartPolicy` 설정은 공식 API 문서상 LiveKit Cloud 전용이다. self-host에서 같은 동작을 당연히 보장한다고 가정하지 않는다.

- agent server process/container 재시작: Kubernetes/배포 플랫폼 supervisor 책임
- 실행 중 job crash 후 재할당: 사용하는 self-host LiveKit/Agents 버전에서 통합 검증
- 재할당 시 중복 자막: session/segment 멱등 규칙으로 방어
- 장기 미할당 dispatch: Spring 또는 별도 reconciler가 ListDispatch/job state로 탐지

---

## 13. 실패와 degraded 동작

| 상황 | 처리 | 재시도/복구 | 코어 서비스 영향 |
|---|---|---|---|
| `LIVEKIT_URL` 오설정 | agent server 등록 실패, readiness false | 배포 설정 수정 전 무한 job 재시도 금지 | 영상·채팅은 별도 경로 유지 |
| credential 오류 | 등록/dispatch 거부, secret은 로그 마스킹 | credential 교체 후 재등록 | AI unavailable |
| `agentName` 불일치 | matching agent가 없어 job 미할당 | Spring/Python config 비교, bounded retry | 라이브는 시작하고 자막 degraded |
| metadata JSON/필수값 오류 | room 처리 전에 job 실패 | 같은 payload 자동 재시도 금지 | 해당 세션 자막만 실패 |
| 지원하지 않는 `contractVersion` | 명시적 incompatible 오류 | 배포 호환성 해결 후 재시도 | 해당 세션 자막만 실패 |
| 잘못된 `roomName` | 엉뚱한 새 room 생성 가능. Python은 job context만으로 업무 매핑 오류를 추론할 수 없음 | Spring의 영속 매핑·통합 테스트로 탐지. 별도 room naming 규칙을 채택하면 Python도 검증 | 본 room 영상에는 영향 없음 |
| 강사 participant 미입장 | `WAITING_INSTRUCTOR` | 설정된 대기 시간 또는 session 종료까지 기다림 | 자막만 대기 |
| 강사 mic 미발행/음소거 | 구독하지 않고 대기 | track_published/unmute 상태 감지 | 영상·채팅 유지 |
| 학생 mic/screen audio 발행 | 조건 불일치로 구독하지 않음 | 재시도 없음 | 영향 없음 |
| LiveKit 일시 단절 | SDK 재연결 동안 audio 소비 중단 | bounded backoff, 복구 후 같은 identity 재구독 | 자막 gap 가능, 영상은 FE 연결 상태에 따름 |
| 중복 dispatch/job | 후발 job 발행 차단·오류 기록 | Spring 멱등 상태 및 dispatch 정리 | 이중 자막 방지 |
| agent job crash | 해당 room job만 실패 | self-host 검증된 재할당 또는 reconciler | 다른 room job은 격리 |
| Redis/STT 장애 | audio 수신과 downstream 상태 분리 | AI-CP2-02 retry/degraded 규칙 | 영상·채팅 유지 |
| session 종료 | 신규 frame 차단, buffer flush, 자원 정리 | 종료 멱등 | 정상 종료 |

---

## 14. 데이터와 관측성

### 소유 데이터

이 기능이 영속 업무 원장을 직접 소유하지 않는다.

- session·lesson·room 매핑과 dispatch 생성 의도: Spring `core` 영역
- LiveKit dispatch/job runtime state: LiveKit
- Python room/job runtime state: job process memory와 관측 시스템
- 자막 데이터: AI-CP2-02의 Redis/저장 계약

Spring은 canola ADR-0011에 따라 `sessionId + agentName`당 하나의 `dispatchId`를 영속화한다. 구체 테이블·컬럼은 backend 구현에서 확정한다.

### 필수 구조화 로그 필드

- 업무: `sessionId`, `lessonId`, `correlationId`
- LiveKit: `roomName`, `roomSid`, `agentName`, `dispatchId`, `jobId`, `workerId`
- media: `instructorIdentity`, `participantSid`, `trackSid`, track kind/source
- lifecycle: 이전 상태, 새 상태, transition reason, retry count, 종료 reason

API secret, participant token, 원문 credential, 전체 metadata의 무분별한 dump는 금지한다.

### 필수 지표

- 등록된 agent server 수와 available/unavailable 수
- active job 수와 agent server별 load
- dispatch 생성 지연, job 할당 지연, room 연결 지연
- 강사 입장 대기 시간, microphone 구독 지연
- dispatch 실패·metadata 거부·agentName mismatch 횟수
- reconnect, job crash, orphan dispatch, duplicate job 횟수
- 정상 종료 대비 비정상 종료 비율

---

## 15. 완료 조건

### 계약

- [x] Spring → LiveKit 명시 dispatch를 canola ADR-0011로 채택했다.
- [x] 기존 `POST /internal/v1/live-sessions` 제안을 폐기하고 `CONTRACT.md §3-5`를 갱신했다.
- [x] `agentName`, metadata schema, `contractVersion`, 강사 identity 규칙을 공유 계약에 고정했다.
- [x] readiness·정상 종료·실패를 동일한 서명 HTTP callback envelope로 Spring에 전달한다.
- [x] `sessionId` 기반 앱 Redis lease로 Python replica 사이의 중복 실행을 방어한다.

### 동작

- [ ] 같은 lesson의 서로 다른 두 session이 서로 다른 room/job/state로 격리된다.
- [ ] 같은 session의 동시 시작 요청이 dispatch 하나로 수렴한다.
- [ ] metadata가 Python의 `ctx.job.metadata`에 손실 없이 전달된다.
- [ ] 접속 전 이미 존재한 강사 mic와 접속 후 발행된 강사 mic를 모두 구독한다.
- [ ] 학생 mic, 강사 screen-share audio, video track은 구독하지 않는다.
- [ ] dispatch 성공, job running, room connected, mic subscribed를 서로 다른 상태로 관측한다.
- [ ] 잘못된 lesson/session 관계는 Spring에서 거부하고 잘못된 metadata는 Python에서 거부한다.

### 실패·운영

- [ ] agentName 불일치와 사용 가능한 agent server 0개 상황에서 라이브 영상·채팅은 유지되고 자막만 degraded 된다.
- [ ] agent server replica를 두 개 이상 띄워 LiveKit가 job을 분산하는지 검증한다.
- [ ] self-host 환경에서 job crash·agent server crash·재등록·중복 자막 방지를 통합 검증한다.
- [ ] 강사 재입장, track 재발행, room 종료에서 consumer와 buffer가 정상 정리된다.
- [ ] secret이 dispatch metadata와 로그에 남지 않는다.

---

## 16. 열린 결정

| 항목 | 현재 권장안 | 확정 위치 |
|---|---|---|
| dispatch 영속 모델 | Spring DB에서 `sessionId + agentName → dispatchId`를 저장할 테이블·컬럼 | backend 구현 ADR |
| callback endpoint·서명 세부 | 공통 envelope의 정확한 path, 인증 header, 오류 code | `CONTRACT.md` 구현 전 보완 |
| 강사 재입장 유예 | MVP는 종료 명령까지 대기, 별도 timeout은 운영 측정 후 도입 | 후속 운영 설정/ADR |
| self-host crash 복구 | 채택 LiveKit/Agents 버전의 실제 재할당 동작과 lease 경합 검증 | 후속 운영 ADR |

---

## 17. 구현 메모와 공식 근거

현재 체크아웃에는 이 기능의 Python 구현 파일과 테스트가 없다. 스파이크 로그만으로 완료 처리하지 않는다.

구현 시 SDK 버전을 lock file에 고정하고, 다음 공식 문서의 API를 기준으로 실제 signature를 검증한다.

- [LiveKit Agent dispatch](https://docs.livekit.io/agents/server/agent-dispatch/): 명시 dispatch, dispatch name, metadata
- [AgentDispatchService API](https://docs.livekit.io/reference/agents/agent-dispatch-service-api/): `CreateDispatch`, dispatch/job 상태와 ID
- [Agent server lifecycle](https://docs.livekit.io/agents/server/lifecycle/): agent server 등록, 가용 worker 할당, job process
- [Job lifecycle](https://docs.livekit.io/agents/server/job/): `JobContext`, metadata 수신, audio frame 처리
- [Selective track subscription](https://docs.livekit.io/transport/media/subscribe/): auto subscribe 비활성화와 `set_subscribed`
- [Self-hosted agent deployment](https://docs.livekit.io/deploy/custom/deployments/): worker pool, load balancing, autoscaling 책임
- [Webhooks and events](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events/): webhook 전달·재시도·event 의미
