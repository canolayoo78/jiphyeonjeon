# LiveKit named-agent dispatch 흐름 (`agentName`)

> 정본 계약: [CONTRACT.md §3-5](../../CONTRACT.md#3-5-spring--livekit--realtime-agent-명시-dispatch) · 결정: [canola ADR-0011](../../decisions/canola/0011-live-agent-dispatch-lifecycle.md) · 기능 정의: [AI-CP2-01](../features/AI-CP2-01-live-agent-lifecycle.md)
>
> 이 문서는 `agentName`을 통한 명시 dispatch가 실제로 어떤 송신자·수신자와 상태를 거쳐 Python job으로 이어지는지 설명하는 참고 문서다. 새로운 서비스 간 계약을 정의하지 않으며, 내용이 다르면 위 정본 계약과 ADR을 우선한다.

마지막 갱신: 2026-07-16

---

## 0. 한 문장으로 이해하기

Python `realtime-agent`가 먼저 `agentName=liveclass-realtime-stt`으로 LiveKit에 등록해 기다리고, Spring이 같은 `agentName`과 `roomName`으로 `CreateDispatch`를 호출하면, LiveKit가 그 이름으로 등록된 가용 agent server 하나에 room job을 전달한다.

여기서 `agentName`은 다음을 의미한다.

```text
agentName = 특정 프로세스의 주소가 아니라 "어떤 종류의 agent가 이 job을 처리할 것인가"를 나타내는 routing key
```

따라서 Spring은 Python 서버의 IP나 replica 번호를 알 필요가 없다. Spring은 LiveKit에 대상 `room`과 논리적인 agent 종류만 말하고, 실제 replica 선택은 LiveKit가 담당한다.

---

## 1. 가장 먼저 구분할 값

| 값 | 예시 | 의미 | 누가 정하는가 |
|---|---|---|---|
| `agentName` | `liveclass-realtime-stt` | 어떤 종류의 agent에 job을 보낼지 정하는 dispatch name | Spring·Python 공통 배포 설정 |
| `roomName` | `live-session-550e8400` | agent가 들어갈 LiveKit room | Spring |
| `sessionId` | `550e8400-e29b-41d4-a716-446655440000` | LiveClass의 한 번의 라이브 실행 ID | Spring core 도메인 |
| `dispatchId` | LiveKit 생성값 | 한 번 생성된 dispatch의 ID | LiveKit |
| `jobId` | LiveKit 생성값 | 선택된 agent server에서 실행되는 room job의 ID | LiveKit |
| `workerId` | LiveKit 생성값 | job을 실제로 수락한 agent server replica의 ID | LiveKit Agents runtime |
| participant `name` | `LiveClass STT` | 방 참가자에게 보이는 표시 이름 | Python job |

`agentName`은 `roomName`, `sessionId`, `jobId`, `workerId`, participant 표시 이름 중 어느 것도 아니다.

LiveClass에서는 다음 두 값이 정확히 일치해야 한다.

```text
Python: @server.rtc_session(agent_name="liveclass-realtime-stt")
                                      ║ exact match
Spring: CreateDispatch.agentName = "liveclass-realtime-stt"
```

대소문자, 하이픈, 접두사를 다르게 쓰면 서로 다른 이름이다. LiveKit가 비슷한 이름을 추측하거나 호환하지 않는다.

---

## 2. 통신은 한 번이 아니라 세 단계다

`CreateDispatch`가 Spring에서 Python으로 바로 보내는 HTTP 요청이라고 이해하면 안 된다. 실제로는 다음 세 통신이 이어진다.

| 단계 | 송신자 | 수신자 | 전달 내용 | 통신의 의미 |
|---|---|---|---|---|
| 1. agent 등록 | Python agent server | LiveKit | dispatch name, 가용성·capacity | 이 이름의 job을 받을 수 있다고 대기 |
| 2. dispatch 생성 | Spring | LiveKit AgentDispatchService | `room`, `agentName`, `metadata` | 이 room에 이 종류의 agent를 배정해 달라는 제어 요청 |
| 3. job 전달 | LiveKit | 선택된 Python agent server | room job과 opaque metadata | 실제 replica 하나에서 job 실행 |

즉 송수신 관계는 다음과 같다.

```text
Spring --CreateDispatch RPC--> LiveKit --job request--> Python realtime-agent
```

- dispatch의 직접 송신자: Spring
- dispatch RPC의 직접 수신자: LiveKit AgentDispatchService
- job request의 송신자: LiveKit
- job의 최종 수신자: 선택된 Python `realtime-agent`
- metadata의 논리적 생산자: Spring
- metadata의 최종 소비자: Python job의 `ctx.job.metadata`

LiveKit는 metadata 안의 `sessionId`나 `lessonId`가 올바른지 해석하지 않는다. 문자열을 job까지 운반할 뿐이다.

---

## 3. 전체 시퀀스

```mermaid
sequenceDiagram
    autonumber
    participant AgentA as Python agent replica A
    participant AgentB as Python agent replica B
    participant LiveKit as LiveKit server
    participant Spring
    participant Room as LiveKit room

    rect rgb(235, 245, 255)
        Note over AgentA,LiveKit: 배포/대기 단계
        AgentA->>LiveKit: outbound worker 연결 + agentName 등록
        AgentB->>LiveKit: outbound worker 연결 + 같은 agentName 등록
        AgentA-->>LiveKit: availability/capacity 갱신
        AgentB-->>LiveKit: availability/capacity 갱신
    end

    rect rgb(240, 255, 240)
        Note over Spring,LiveKit: 라이브 시작 제어 단계
        Spring->>Spring: 권한·session/lesson/room·멱등성 검증
        Spring->>LiveKit: CreateDispatch(room, agentName, metadata)
        par dispatch RPC 응답
            LiveKit-->>Spring: AgentDispatch(dispatchId, state)
            Note over Spring: 응답 수신은 STT 준비 완료가 아님
        and 비동기 job routing
            LiveKit->>AgentB: matching name의 가용 replica에 job request
            AgentB-->>LiveKit: job accept (기본 자동, on_request로 제어 가능)
            AgentB->>AgentB: job용 격리 process에서 entrypoint 실행
            AgentB->>AgentB: ctx.job.metadata와 ctx.job.room 검증
            AgentB->>LiveKit: 지정 room 연결
            LiveKit-->>AgentB: participant/publication/track event
            AgentB->>Room: 강사 microphone track만 명시 구독
        end
        Note over Spring,AgentB: RPC 응답과 job routing의 선후는 계약하지 않음
    end
```

위 그림에서 LiveKit가 AgentB를 골랐다고 해서 AgentA가 장애라는 뜻은 아니다. 두 replica가 같은 `agentName` pool에 있고, 해당 시점의 가용성·분배 결과에 따라 하나만 선택된 것이다.

---

## 4. 1단계: Python이 `agentName`으로 먼저 등록한다

### 등록 코드의 의미

Python entrypoint는 다음과 같은 형태로 dispatch name을 선언한다.

```python
import os

from livekit.agents import AgentServer, JobContext, ServerType, cli

AGENT_NAME = os.environ["STT_AGENT_NAME"]
server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME, type=ServerType.ROOM)
async def realtime_stt_job(ctx: JobContext) -> None:
    ...


if __name__ == "__main__":
    cli.run_app(server)
```

권장 배포 설정은 다음과 같다.

```dotenv
STT_AGENT_NAME=liveclass-realtime-stt
LIVEKIT_URL=wss://livekit.example.com
LIVEKIT_API_KEY=...
LIVEKIT_API_SECRET=...
```

이 코드 조각은 등록값의 의미를 보여 주기 위한 것이다. 실제 `AgentServer` 생성, CLI 시작, shutdown 설정은 채택하는 LiveKit Agents SDK 버전에 맞춰 구현한다.

agent server 프로세스가 시작되면 LiveKit Agents framework가 다음을 수행한다.

1. 설정된 LiveKit 환경으로 outbound WebSocket worker 연결을 만들고 agent server를 등록한다.
2. 이 entrypoint가 받을 dispatch name을 LiveKit에 알린다.
3. 현재 load와 새 job을 받을 수 있는지에 관한 정보를 교환한다.
4. job request가 올 때까지 장기 실행 상태로 대기한다.

별도의 “dispatch 수신용 FastAPI endpoint”를 열거나 Python 주소를 Spring에 등록하지 않는다. `cli.run_app(server)`로 시작된 Agents framework가 LiveKit WebSocket 연결을 유지하며 job request를 받는다. 일반 dispatch 동작을 위해 Python agent server의 inbound host나 public port를 열 필요도 없다. 필요하다면 기본 `8081` health endpoint만 내부망에 노출한다.

같은 코드와 같은 `agentName`으로 replica A, B, C를 실행하면 세 replica는 같은 종류의 job을 받을 수 있는 후보군이 된다.

```text
liveclass-realtime-stt
├─ replica A: available
├─ replica B: available
└─ replica C: load threshold 초과
```

LiveKit는 available replica 중 하나를 선택할 수 있지만, self-host 배포의 Pod·VM·GPU instance를 새로 생성하지는 않는다. replica 배포와 autoscaling은 우리 인프라 책임이다.

### 이름이 있는 agent의 중요한 특성

`@server.rtc_session(agent_name=...)`처럼 이름을 지정한 agent는 명시 dispatch 대상이다. 이름을 지정하지 않는 automatic dispatch agent처럼 모든 새 room에 자동으로 들어가지 않는다.

---

## 5. 2단계: Spring이 `CreateDispatch`를 발행한다

### Spring이 먼저 검증할 것

Spring은 LiveKit를 호출하기 전에 다음을 검증한다.

1. 요청자가 해당 라이브를 시작할 강사 권한을 가졌는가
2. `sessionId`가 존재하고 시작 가능한 상태인가
3. `sessionId`가 전달할 `lessonId`에 속하는가
4. 이 session에 할당된 정확한 `roomName`은 무엇인가
5. `sessionId + agentName`에 이미 활성 dispatch가 있는가

이 검증은 LiveKit나 Python이 대신하지 않는다.

### Spring Java server SDK 호출

Spring은 LiveKit Kotlin/Java server SDK의 `AgentDispatchServiceClient`를 통해 다음 세 값을 전송한다. 현재 공식 SDK API는 Java에서 다음 형태로 호출할 수 있다.

```java
import io.livekit.server.AgentDispatchServiceClient;
import livekit.LivekitAgentDispatch;
import retrofit2.Response;

AgentDispatchServiceClient client =
        AgentDispatchServiceClient.createClient(
                livekitUrl,
                livekitApiKey,
                livekitApiSecret
        );

Response<LivekitAgentDispatch.AgentDispatch> response =
        client.createDispatch(
                roomName,
                "liveclass-realtime-stt",
                metadataJson
        ).execute();

if (!response.isSuccessful() || response.body() == null) {
    throw new IllegalStateException("LiveKit dispatch failed");
}

String dispatchId = response.body().getId();
```

호출 인자 순서는 `roomName`, `agentName`, `metadataJson`이다. 반환형은 Retrofit `Response<AgentDispatch>`이므로 non-2xx와 빈 body를 명시적으로 확인해야 한다.

현재 checkout에는 LiveKit server SDK 의존성이 아직 추가되지 않았다. 따라서 위 코드는 공식 SDK의 현재 API 형태를 설명하는 참고 예시이며 현재 저장소에서 바로 컴파일되는 구현물이 아니다. 정확한 의존성 버전, timeout, 재시도, Spring Bean 구성과 오류 매핑은 SDK 버전을 고정할 때 확정한다.

### 실제 wire API의 형태

SDK 내부에서는 LiveKit의 Twirp 기반 server API를 호출한다.

```http
POST https://<livekit-host>/twirp/livekit.AgentDispatchService/CreateDispatch
Authorization: Bearer <roomAdmin 권한으로 서명된 JWT>
Content-Type: application/json
```

```json
{
  "room": "live-session-550e8400",
  "agentName": "liveclass-realtime-stt",
  "metadata": "{\"contractVersion\":\"1\",\"sessionId\":\"550e8400-e29b-41d4-a716-446655440000\",\"lessonId\":\"22222222-2222-4222-8222-222222222222\",\"instructorIdentity\":\"instructor:user-42\",\"correlationId\":\"01JZ...\"}"
}
```

LiveKit wire API는 `agent_name`과 `agentName`을 모두 받을 수 있지만, 우리 서비스 코드와 자체 JSON은 `camelCase`를 사용한다. Server SDK를 사용하면 인증 헤더와 직렬화를 SDK가 처리하므로 raw HTTP를 직접 조립하지 않는 것이 기본이다.

`LIVEKIT_API_SECRET` 자체를 요청 body에 보내는 것은 아니다. Spring의 server SDK가 secret으로 `roomAdmin` 권한 JWT를 서명하고, LiveKit에는 그 bearer token이 전송된다. secret과 token은 dispatch metadata나 일반 로그에 넣지 않는다.

### metadata는 JSON 객체가 아니라 JSON 문자열이다

`CreateDispatch.metadata`의 타입은 문자열이다. 구조화된 값을 전달하기 위해 JSON을 한 번 직렬화해 문자열 필드에 넣는다.

```json
{
  "contractVersion": "1",
  "sessionId": "550e8400-e29b-41d4-a716-446655440000",
  "lessonId": "22222222-2222-4222-8222-222222222222",
  "instructorIdentity": "instructor:user-42",
  "correlationId": "01JZ..."
}
```

`roomName`은 이미 dispatch의 `room` 필드에 있으므로 metadata에 중복하지 않는다. 공식 최대 크기는 512 KiB지만, LiveClass에서는 위와 같은 작은 식별자만 전달한다.

### 응답이 의미하는 것

`CreateDispatch`는 `AgentDispatch`를 반환하며 다음 정보를 포함한다.

- `id`: `dispatchId`
- `agentName`
- `room`
- `metadata`
- `state.jobs`: 이 dispatch와 연결된 job 목록과 상태

하지만 HTTP/RPC 성공은 **dispatch 레코드가 만들어졌다는 뜻**이지 다음을 보장하지 않는다.

- matching agent server가 이미 선택됨
- Python entrypoint가 실행됨
- room 연결 완료
- 강사 microphone 구독 완료
- STT provider 준비 완료

Spring은 반환된 `dispatchId`를 `sessionId + agentName`에 연결해 저장하고, 준비 상태를 별도로 관측해야 한다.

### room 이름 오타가 위험한 이유

`CreateDispatch.room`으로 지정한 room이 없으면 LiveKit가 그 이름의 room을 자동 생성할 수 있다. 따라서 잘못된 `roomName`을 보내도 단순한 `404`가 아니라 의도하지 않은 새 room과 agent job이 만들어질 수 있다.

Spring이 session과 room 매핑을 먼저 확정하고, 그 저장값만 dispatch에 사용해야 하는 이유가 여기에 있다.

---

## 6. 3단계: LiveKit가 matching agent server 하나를 선택한다

LiveKit는 다음 조건으로 agent server를 찾는다.

```text
dispatch.agentName == agent server에 등록된 dispatch name
AND agent server가 available 상태
```

LiveKit는 matching agent server가 전달하는 가용성·load 정보를 이용해 job을 server 하나에 단일 할당한다. 공식 self-host 배포 문서는 round-robin 분배를 설명하지만, 구체 선택 알고리즘과 replica 선택 순서는 버전별 구현 세부이므로 LiveClass의 애플리케이션 계약으로 두지 않는다. 선택된 server가 제한 시간 안에 job을 수락하지 못하면 LiveKit가 다른 available server로 전달할 수 있다.

Agents SDK에서 `load_fnc`는 agent server의 현재 부하를 `0.0`부터 `1.0` 사이 값으로 계산하고, `load_threshold`를 넘은 server는 새 job을 받지 않는다. 현재 공식 Python SDK의 기본값은 CPU 사용률 기반이며 production 기본 threshold는 `0.7`이다. GPU STT에서는 CPU만으로 실제 수용량을 표현하기 어려울 수 있으므로 구현 단계에서 동시 STT session 수나 GPU VRAM을 반영한 load 정책을 별도로 검증한다.

이때 단일 할당의 범위를 정확히 이해해야 한다.

- 하나의 room-type dispatch에는 동시에 job이 최대 하나다.
- 하나의 job은 agent server 하나에만 배정된다.
- 하지만 Spring이 같은 room에 `CreateDispatch`를 두 번 호출하면 dispatch 자체가 두 개 생길 수 있다.

즉 LiveKit의 single assignment가 Spring의 시작 요청 멱등성을 대신하지 않는다. 같은 session에서 STT agent 하나만 실행하려면 Spring이 `sessionId + agentName` 기준 중복 생성을 막아야 한다.

`agentName`이 틀리거나 해당 이름의 가용 agent server가 0개라면 `CreateDispatch` 응답만으로 실패를 확정하거나 성공을 선언해서는 안 된다. `ListDispatch`로 job 목록과 `JobState.status`를 확인한다. 공개 AgentDispatchService에는 worker registry 조회 API가 없으므로 agent server 등록·가용성은 각 agent server의 `8081` health endpoint, 로그와 metric으로 별도 관측한다.

서로 다른 코드와 역할을 가진 agent들을 같은 `agentName`으로 등록해서도 안 된다. 어떤 replica가 선택될지는 Spring이 지정하지 않으므로 같은 이름의 모든 replica는 동일한 job 계약과 동작을 제공해야 한다.

---

## 7. 4단계: 선택된 Python job이 metadata를 받는다

LiveKit Agents framework는 선택된 agent server에서 job을 실행하고 entrypoint에 `JobContext`를 전달한다.

```python
import json
from uuid import UUID

from livekit.agents import AutoSubscribe, JobContext


@server.rtc_session(agent_name="liveclass-realtime-stt")
async def realtime_stt_job(ctx: JobContext) -> None:
    metadata = json.loads(ctx.job.metadata)

    if metadata.get("contractVersion") != "1":
        raise ValueError("unsupported dispatch metadata contractVersion")

    session_id = metadata["sessionId"]
    lesson_id = UUID(metadata["lessonId"])
    instructor_identity = metadata["instructorIdentity"]
    correlation_id = metadata["correlationId"]

    assigned_room_name = ctx.job.room.name
    if not assigned_room_name:
        raise ValueError("dispatch job has no room name")

    await ctx.connect(auto_subscribe=AutoSubscribe.SUBSCRIBE_NONE)

    if ctx.room.name != assigned_room_name:
        raise ValueError("connected room does not match assigned room")

    # 연결 후 instructor participant/publication을 찾아 선택 구독한다.
    ...
```

Python은 연결 전과 연결 후의 검증을 구분한다.

연결 전:

- metadata가 JSON 문자열인가
- `contractVersion`이 지원되는가
- 필수 필드가 존재하고 타입·형식이 올바른가
- LiveKit job에 할당된 room 이름 `ctx.job.room.name`이 비어 있지 않은가

연결 후:

- 실제 연결된 `ctx.room.name`이 `ctx.job.room.name`과 일치하는가
- 해당 room에서 신뢰 가능한 `instructorIdentity` participant를 찾았는가
- 선택할 publication이 microphone source의 audio track인가

Python은 Spring의 core DB를 직접 읽어 `sessionId ↔ lessonId` 소유 관계를 다시 판정하지 않는다. 업무 관계 검증은 Spring, 전달 형식과 실제 room/track 검증은 Python 책임이다.

metadata와 `ctx.job.room.name` 검증이 끝난 뒤 Python은 room에 연결한다. 강사 microphone만 받아야 하므로 모든 audio를 자동 구독하지 않고 `AutoSubscribe.SUBSCRIBE_NONE`으로 연결한 뒤, 연결된 room 이름과 강사 identity, microphone source를 검증해 일치하는 publication만 명시적으로 구독한다. 이 이후의 오디오/STT 처리는 [AI-CP2-02](../features/AI-CP2-02-live-caption-streaming.md)가 담당한다.

---

## 8. 상태를 한 덩어리로 보지 않는다

| 순서 | 상태 | 공식 상태인가 | 무엇을 증명하는가 |
|---|---|---|---|
| 1 | agent server registered/available | Agent runtime 관측값 | matching job을 받을 후보가 존재함 |
| 2 | `DISPATCH_CREATED` | 우리 관측 용어 | `CreateDispatch`가 `dispatchId`를 반환함 |
| 3 | `JS_PENDING` | LiveKit `JobStatus` | job이 만들어졌지만 아직 실행 전임 |
| 4 | `JS_RUNNING` | LiveKit `JobStatus` | agent server에서 job이 실행 중임 |
| 5 | `ROOM_CONNECTED` | 우리 application 상태 | Python job이 room 연결을 완료함 |
| 6 | `MIC_SUBSCRIBED` | 우리 application 상태 | 강사 microphone track 구독을 완료함 |
| 7 | `STT_RUNNING` | 우리 application 상태 | STT stream이 실제 입력을 받을 준비가 됨 |
| 8 | `JS_SUCCESS` / `JS_FAILED` | LiveKit `JobStatus` | job 실행이 성공 또는 실패로 종료됨 |

사용자에게 “AI 자막 준비 완료”를 보여 주려면 최소한 `CreateDispatch` 성공과 `MIC_SUBSCRIBED` 또는 `STT_RUNNING`을 구분해야 한다.

---

## 9. MQ처럼 보이지만 RabbitMQ는 아니다

비슷한 점은 생산자가 실행할 worker를 직접 고르지 않고 중간 시스템에 job을 맡긴다는 것이다. 하지만 책임은 다르다.

| 구분 | LiveKit agent dispatch | RabbitMQ |
|---|---|---|
| 주 목적 | 특정 room에 실시간 agent 배정 | 메시지 저장과 비동기 처리 |
| routing 기준 | room, dispatch name, agent availability | exchange, routing key, queue |
| worker 상태 | agent server가 availability·capacity 교환 | consumer가 queue에서 소비 |
| 저장·재생 | 범용 durable backlog로 사용하지 않음 | durable queue, ack, DLQ, 재처리 가능 |
| LiveClass 사용처 | 방별 실시간 STT job | PPTX 파싱·embedding 같은 배치 job |

따라서 LiveKit가 하는 일은 “MQ에 영속 메시지를 쌓는다”기보다 “현재 실행 중인 named agent pool에서 room job을 맡을 server 하나를 연결한다”에 가깝다.

---

## 10. 실패와 재시도 기준

| 상황 | 실제 의미 | 처리 기준 |
|---|---|---|
| Python agent server가 아직 기동되지 않음 | matching available server가 없음 | 라이브 영상·채팅은 계속, 자막은 degraded; dispatch 상태와 agent health·로그·metric을 각각 관측 |
| Spring과 Python의 `agentName` 불일치 | 서로 다른 agent 종류로 간주됨 | 양쪽 `STT_AGENT_NAME` 설정 비교, 이름을 추측해 fallback하지 않음 |
| `CreateDispatch` timeout | LiveKit에 생성됐지만 응답만 유실됐을 수 있음 | 즉시 재생성하지 않고 room의 dispatch 목록에서 `agentName`과 metadata의 `sessionId`·`correlationId`까지 대조; 한 건일 때만 복구 |
| 같은 시작 요청 동시 처리 | dispatch가 여러 개 생성될 수 있음 | Spring DB의 `sessionId + agentName` unique/lock으로 수렴 |
| 잘못된 `roomName` | 오타 이름으로 새 room이 생성될 수 있음 | Spring 저장 매핑만 사용하고 통합 테스트로 탐지 |
| metadata JSON 오류 | LiveKit는 opaque 문자열이라 검출하지 않음 | Python이 연결·자막 발행 전에 실패 처리 |
| server credential/JWT 오류 | `CreateDispatch` 자체가 인증·인가 실패 | `roomAdmin` grant와 환경별 credential 확인 |
| `JS_RUNNING`이지만 microphone 없음 | job과 room은 정상이나 자막 입력이 없음 | `instructorIdentity`·track source를 점검하고 별도 readiness 실패 처리 |

AI dispatch 실패 때문에 코어 라이브 시작을 롤백하지 않는다. 사용자에게는 자막 기능만 degraded임을 표시하고 영상·채팅은 유지한다.

---

## 11. 구현·운영 체크리스트

### Spring

- [ ] `STT_AGENT_NAME=liveclass-realtime-stt`을 환경 설정으로 관리한다.
- [ ] `CreateDispatch` 전에 권한, session/lesson/room 관계를 검증한다.
- [ ] `sessionId + agentName` 기준으로 dispatch 생성을 멱등하게 처리한다.
- [ ] `dispatchId`, `sessionId`, `roomName`, `correlationId`를 함께 저장·로깅한다.
- [ ] timeout 재시도 전 `ListDispatch(roomName)` 결과를 `agentName`과 metadata의 `sessionId`·`correlationId`까지 대조한다. 일치 결과가 여러 개이거나 모호하면 새 dispatch를 만들지 않고 reconciliation 대상으로 남긴다.
- [ ] server credential, bearer token, metadata 원문 전체를 일반 로그에 남기지 않는다.

### Python realtime-agent

- [ ] Spring과 동일한 `STT_AGENT_NAME`으로 agent entrypoint를 등록한다.
- [ ] 공개 Dispatch API와 별개로 `8081` health endpoint, agent 로그·metric에서 LiveKit 연결과 load/availability를 관측한다.
- [ ] `ctx.job.metadata`를 schema와 `contractVersion` 기준으로 검증한다.
- [ ] `dispatchId`, `jobId`, `workerId`, `sessionId`, `correlationId`를 연결해 로깅한다.
- [ ] metadata 검증 실패 시 room 오디오와 자막을 처리하지 않는다.
- [ ] room 연결, 강사 mic 구독, STT 준비를 서로 다른 metric/state로 기록한다.

### 통합 검증

- [ ] 같은 `agentName` replica 2개 중 job 하나가 한 replica에만 할당된다.
- [ ] 다른 `agentName`으로 dispatch하면 STT agent가 job을 받지 않는다.
- [ ] matching agent server가 0개일 때 코어 라이브는 유지되고 자막만 degraded 된다.
- [ ] 동시 시작 요청 두 개가 `dispatchId` 하나로 수렴한다.
- [ ] timeout 뒤 조회·복구가 중복 dispatch를 만들지 않는다.
- [ ] 잘못된 room 이름이 의도하지 않은 room을 만드는 위험을 테스트가 검출한다.
- [ ] `CreateDispatch` 성공과 `MIC_SUBSCRIBED` 준비 상태가 구분된다.

---

## 12. 자주 생기는 오해

### LiveKit에 agent를 부착하는 기능이 있는가?

있다. LiveKit가 말하는 dispatch는 named agent의 room job을 가용 agent server에 배정하는 기능이다. 다만 Python container나 GPU instance를 생성해 주는 배포 기능은 아니다.

### Spring이 dispatch를 보내면 Python FastAPI가 받는가?

아니다. Spring의 직접 수신자는 LiveKit AgentDispatchService다. LiveKit가 등록 채널을 통해 선택한 `realtime-agent`에 job request를 전달한다. `ai-api` FastAPI는 이 흐름에 참여하지 않는다.

### `agentName`에 Python 서버 주소를 넣는가?

아니다. `agentName`은 `liveclass-realtime-stt` 같은 논리 이름이다. 서버 주소와 credential은 각 서비스의 LiveKit 환경 설정에 둔다.

### 같은 이름의 replica가 여러 개면 모두 room에 들어오는가?

하나의 job은 한 agent server에만 배정된다. 다만 Spring이 dispatch 자체를 중복 생성하면 각 dispatch에서 job이 생길 수 있으므로 Spring 멱등성이 필요하다.

### `CreateDispatch`가 200이면 자막 준비가 끝난 것인가?

아니다. dispatch 생성, job running, room connected, mic subscribed, STT running은 서로 다른 단계다.

---

## 공식 참고 자료

- [LiveKit Agent dispatch](https://docs.livekit.io/agents/server/agent-dispatch/): dispatch name, explicit dispatch, metadata
- [LiveKit Agent server lifecycle](https://docs.livekit.io/agents/server/lifecycle/): agent 등록, 가용성, job 전달
- [LiveKit AgentDispatchService API](https://docs.livekit.io/reference/agents/agent-dispatch-service-api/): Twirp endpoint, 인증, 요청·응답과 job 상태
- [LiveKit Job lifecycle](https://docs.livekit.io/agents/server/job/): Python entrypoint, `ctx.job.metadata`, room 연결
- [LiveKit self-hosted deployments](https://docs.livekit.io/deploy/custom/deployments/): balanced job distribution, single assignment, load threshold, autoscaling 경계
- [LiveKit Kotlin/Java `AgentDispatchServiceClient`](https://github.com/livekit/server-sdk-kotlin/blob/main/src/main/kotlin/io/livekit/server/AgentDispatchServiceClient.kt): Java client 생성과 `createDispatch(room, agentName, metadata)` 호출 형태
