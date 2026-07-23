# Python AI 기능 문서

> 정본 아키텍처: [ARCHITECTURE.md](../ARCHITECTURE.md) · 공유 계약: [CONTRACT.md](../CONTRACT.md) · 연동 설명과 후속 후보: [AI-BACKEND-INTEGRATION.md](AI-BACKEND-INTEGRATION.md)

이 디렉터리는 Python AI가 **왜, 언제, 무엇을 처리하는지** 정의한다. 서비스 간 payload와 상태코드는 이곳에서 새로 확정하지 않는다. 공유 경계를 바꾸는 내용은 `CONTRACT.md`와 ADR이 정본이고, 이 문서는 그 계약을 사용해 Python 내부 책임·처리 규칙·실패 동작·완료 조건을 설명한다.

## 1. 먼저 합의할 관점

Python AI는 FastAPI 한 프로세스가 아니다.

| 실행 단위 | 런타임 | 책임 | 시작 CP |
|---|---|---|---|
| `ai-api` | FastAPI 요청/응답 | 근거 기반 Q&A SSE, 용어 설명 | CP3 |
| `ai-worker` | RabbitMQ consumer | PPTX 파싱, chunk, embedding, 후보 생성 | CP3 |
| `realtime-agent` | LiveKit 장기 실행 job | 방별 오디오 구독, 스트리밍 STT, 자막 발행 | CP2 |

- FastAPI의 `BackgroundTasks`로 장시간 STT나 PPTX 작업을 실행하지 않는다.
- 브라우저는 Python을 직접 호출하지 않는다. Spring이 인증·수강 권한·정책·비용 한도를 검증한 뒤 내부 호출한다.
- Python은 `ai` 스키마만 쓴다. 강사가 수정·게시하는 공식 데이터인 `core` 스키마는 Spring이 쓴다.
- AI 장애는 영상·채팅·수강·다시보기를 중단시키지 않는다.

근거: [songjeongki ADR-0006](../decisions/songjeongki/0006-backend-spring-plus-python-ai.md), [songjeongki ADR-0011](../decisions/songjeongki/0011-ai-three-services.md), [songjeongki ADR-0012](../decisions/songjeongki/0012-hybrid-queue.md).

## 2. 문서 읽는 순서

1. [ARCHITECTURE.md](../ARCHITECTURE.md): 제품과 서비스 책임
2. [CONTRACT.md](../CONTRACT.md): 여러 팀이 함께 지켜야 하는 확정 계약
3. [AI-BACKEND-INTEGRATION.md](AI-BACKEND-INTEGRATION.md): Java↔Python 구현 설명과 후속 후보
4. [LiveKit named-agent dispatch 흐름](references/LIVEKIT-NAMED-AGENT-DISPATCH-FLOW.md): `agentName` 등록·dispatch·job 할당의 기술 참고
5. [공유 STT GPU runtime 설계·실험 계획](references/SHARED-STT-GPU-RUNTIME.md): 로컬 모델의 방별 격리·batching·용량 검증
6. 이 디렉터리의 기능 문서: Python 처리 규칙과 인수 조건
7. 코드와 테스트: 실제 구현 증거

기술 참고 문서는 SDK 동작을 풀어 설명하는 비정본 문서다. 서로 다르면 위 순서에서 더 앞선 정본 문서를 우선한다. 후속 후보를 채택해 공유 계약이 바뀌면 같은 변경에서 `CONTRACT.md`, 관련 ADR, 양쪽 계약 테스트를 갱신한다.

## 3. 기능 지도

| ID | 기능 | 주 실행 단위 | 상태 | 문서 |
|---|---|---|---|---|
| `AI-CP2-01` | 라이브 세션 dispatch와 방별 realtime-agent 수명주기 | `realtime-agent` | Draft | [문서](features/AI-CP2-01-live-agent-lifecycle.md) |
| `AI-CP2-02` | 스트리밍 STT와 실시간 자막 | `realtime-agent` | Draft | [문서](features/AI-CP2-02-live-caption-streaming.md) |
| `AI-CP2-03` | Markdown 정제 자막 | 실행 위치 합의 필요 | Proposed | [문서](features/AI-CP2-03-refined-transcript.md) |
| `AI-CP3-01` | PPTX 지식화와 인덱스 수명주기 | `ai-worker` | Draft | [문서](features/AI-CP3-01-material-indexing.md) |
| `AI-CP3-02` | 근거 기반 Q&A 스트리밍 | `ai-api` | Draft | [문서](features/AI-CP3-02-grounded-qa-streaming.md) |
| `AI-CP3-03` | 전문용어 후보와 근거 설명 | `ai-worker`, `ai-api` | Outline | [문서](features/AI-CP3-03-terminology.md) |

상태 의미:

| 상태 | 의미 |
|---|---|
| `Outline` | 제품 목적만 있고 공유 입출력 계약은 아직 없음 |
| `Proposed` | 구체 제안은 있으나 정본 계약과 ADR에 반영되지 않음 |
| `Draft` | 구현 규칙을 논의 중이며 열린 결정이 남아 있음 |
| `Ready` | 계약·인수 조건이 합의되어 구현 착수 가능 |
| `In progress` | 구현 중 |
| `Done` | 코드·계약 테스트·품질 게이트 증거가 있음 |

현재 `realtime-agent` 기능 코드와 EC2 `ai-api`·`ai-worker` 실행 기반이 있다. 다만 기능별 완료
조건을 모두 통과한 항목만 `Done`으로 표시하며, 서비스 골격만으로 CP3 기능을 완료 처리하지 않는다.

## 4. 기능과 공통 기반 작업의 구분

다음은 모든 기능이 사용하는 **플랫폼 작업**이며 개별 사용자 기능으로 세지 않는다.

| 기반 작업 | 최소 범위 |
|---|---|
| Python workspace | 의존성 잠금, 공통 설정, 세 실행 단위의 독립 entrypoint |
| FastAPI 기반 | internal 인증, 요청 추적, health/readiness, SSE 취소 처리 |
| 외부 client | PostgreSQL/pgvector, Redis, RabbitMQ, MinIO, LiveKit, model gateway |
| 운영 기반 | 구조화 로그, `correlationId`, metric, timeout, graceful shutdown |
| 검증 기반 | unit test, contract test, 모델 품질용 고정 평가 샘플 |

플랫폼 코드는 세 실행 단위가 공유할 수 있지만, 프로세스 전역에 방별 상태를 두어 인스턴스 확장을 막지 않는다.

## 5. 구현 순서

1. T0: Python workspace와 공통 운영 기반을 만들고 STT 스파이크 결과를 재현한다.
2. CP2: `AI-CP2-01` → `AI-CP2-02`를 한 방 end-to-end로 검증한다.
3. `AI-CP2-03`은 live/refined 계약과 실행 위치를 합의한 뒤 붙인다.
4. CP3: `AI-CP3-01`로 자료 검색 기반을 만든 뒤 `AI-CP3-02`, `AI-CP3-03`을 구현한다.
5. CP4/5의 2-pass 교정, 챕터·노트·퀴즈 후보는 해당 CP 착수 때 별도 기능 문서로 승격한다.

## 6. 구현 전 해소할 계약 충돌

현재 정본과 상세 초안에는 다음 차이가 남아 있다. 기능 문서는 한쪽을 확정된 사실처럼 복제하지 않는다.

| 항목 | `CONTRACT.md` 정본 | AI 연동 초안 | 필요한 결정 |
|---|---|---|---|
| 자막 topology | 세션별 stream, `partial/final/revised` | 고정 live/refined stream, `delta`와 Markdown block | stream key, 이벤트 의미, 저장 책임 |
| PPTX 결과 | 서명 HTTP callback | RabbitMQ `material.status` | 결과 transport와 멱등 기준 |
| FE 전달 | WebSocket | 일부 SSE 표현 | Python은 Spring 내부 계약까지만 소유; Spring→FE 방식 확정 |

라이브 agent 시작·종료 방식은 [canola ADR-0011](../decisions/canola/0011-live-agent-dispatch-lifecycle.md)에서 Spring → LiveKit explicit dispatch로 채택했고, `CONTRACT.md §3-5`와 연동 문서를 갱신했다. 위 표의 남은 선택은 공유 계약 변경이므로 합의 후 ADR을 만들고 `CONTRACT.md`와 계약 테스트를 함께 고친다.

## 7. 후속 기능 백로그

- 종료 후 2-pass 자막 교정
- 챕터·구조 노트 후보 생성
- 퀴즈 후보 생성(채점은 Spring 책임)
- RAG 평가 게이트와 reranker 고도화

입출력과 오너가 합의되기 전에는 빈 기능 문서를 만들지 않는다. 착수할 때 [기능 문서 템플릿](FEATURE-TEMPLATE.md)을 복사한다.
