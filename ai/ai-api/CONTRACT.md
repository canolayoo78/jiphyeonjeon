# `ai-api` 계약 안내

Spring↔AI RAG HTTP/SSE 통신 규격의 단일 정본은 루트
[`docs/ai-rag-api.md`](../../docs/ai-rag-api.md)다.

다음 내용은 정본 문서에서만 관리하며 이 파일에 복제하지 않는다.

- 내부 URL·header·HS256 JWT profile
- request body와 field 제약
- SSE event·source·terminal 불변식
- HTTP 상태·오류 code
- timeout·중복·재시도·취소 정책
- Spring/Python 계약 테스트와 완료 기준

이 파일은 `ai-api` 폴더에서 정본을 찾기 위한 포인터와 Python 내부 runtime 경계만 기록한다. Java 채택 전
정본 상태는 `Draft`이며 실제 Spring 인증기는 아직 배선되지 않아 endpoint는 `503`으로 닫혀 있다.

## Python 내부 runtime 경계

아래 항목은 Spring wire 계약이 아니라 `ai-api` 구현 내부의 adapter 경계다.

| 영역 | 내부 경계 |
|---|---|
| realtime caption | Redis stream `ai:captions:live`, consumer group `ai-rag-live-v1` |
| caption 시간 | 최신 `(sessionId, sttSessionId)` attempt의 `streamElapsedMs` |
| material 검색 | 요청 `lessonId`와 `ai.material_version.state='ACTIVE'`를 SQL에서 강제 |
| query embedding | 인증된 BGE `POST /internal/v1/embeddings`, 1024차원 normalized vector |
| answer model | GMS OpenAI-compatible gateway, prompt에는 질문과 선택된 evidence만 포함 |
| lifecycle | FastAPI lifespan이 caption consumer와 외부 client를 시작·drain·close |
| readiness | `/readyz`는 외부 dependency health가 아니라 process lifespan 준비 상태 |
| request registry | active/recent `requestId`를 한 process에서만 제한 |

세부 구현 책임은 각 폴더 README를 따른다.

- [`app/captions/`](app/captions/README.md)
- [`app/retrieval/`](app/retrieval/README.md)
- [`app/adapters/`](app/adapters/README.md)
- [`app/rag/`](app/rag/README.md)

## 공유 계약 승격 전 후속 항목

- Spring 담당의 [`docs/ai-rag-api.md`](../../docs/ai-rag-api.md) 채택
- Java session/HLS clock과 realtime-agent `streamElapsedMs` 변환 검증
- multi-replica request registry와 SSE 재연결 정책
- multi-replica caption context·abandoned Redis PEL 처리
- 실제 평가 corpus 기반 retrieval threshold·GMS 품질 평가
