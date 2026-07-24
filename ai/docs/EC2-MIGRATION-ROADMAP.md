# EC2 AI 연동 마이그레이션·레거시 제거 로드맵

## 목표

Spring/LiveKit/앱 Redis가 있는 EC2에 실시간 자막 control/data plane을 구현한다. 이전 `ai/app`은
새 realtime-agent가 책임을 인수하고 검증한 뒤 제거한다. 운영 기능이 아니었던 `ai/RAG` PoC는
실행 역참조와 보존 자산이 없음을 확인한 뒤 제거하고, CP3 RAG는 새 계약으로 구현한다.

## 최종 구조

```text
EC2
├─ Spring
│  ├─ LiveKit named-agent dispatch
│  ├─ live-agent lifecycle callback 수신
│  ├─ Redis caption consumer
│  ├─ caption 원본 저장·FE 전달
│  └─ 라이브 종료 orchestration
├─ LiveKit + Egress
├─ 앱 Redis                    # lease + ai:captions:live
└─ LiveKit 전용 Redis          # caption 저장 금지

GPU 서버
└─ ai/realtime-agent           # 별도 담당
```

## 커밋 단위

### M0-A. AI 실행 설정 기준선 정리

권장 커밋: `chore: AI 실행 설정 충돌 정리`

- `ai/pyproject.toml`, `ai/.env.example`의 conflict marker를 제거한다.
- `.env.example`에는 빈 값과 설명만 두고 실제 credential을 제거한다.
- `ai/realtime-agent` lint/test가 독립적으로 실행되는지 확인한다.

완료 게이트:

- [ ] 설정 파일 conflict marker 없음
- [ ] example/문서 secret scan
- [ ] `ai/realtime-agent` Ruff/pytest 통과

### M0-B. 마이그레이션 문서 기준선 고정

권장 커밋: `docs: EC2 AI 연동 작업 기준선 정리`

- 서버별 workplan, 통신 계약, 본 로드맵을 확정한다.
- `ai/AGENTS.md`, `ai/realtime-agent/README.md`를 현재 LiveKit Agents 구조에 맞춘다.
- 구형 설명 문서는 legacy 표시만 하고 아직 삭제하지 않는다.
- 실제 legacy marker는 삭제 inventory에 기록하고 제품 실행 경로와 구분한다.

완료 게이트:

- [ ] 신규 문서 링크 검사
- [ ] 제품 실행·설정 경로에 conflict marker 없음
- [ ] legacy marker 파일이 M6 삭제 inventory에 포함됨
- [ ] `ai/realtime-agent` Ruff/pytest 통과
- [ ] M1 이후 변경과 섞이지 않은 독립 커밋

### M1. Spring lifecycle callback 수신

권장 커밋: `feat: realtime-agent 상태 callback 수신`

- `POST /internal/v1/ai/live-agent-status`를 구현한다.
- raw body HMAC-SHA256, timestamp 5분, `eventId == Idempotency-Key`를 검증한다.
- `external_event_inbox` 또는 전용 상태 테이블로 event ID 멱등성을 보장한다.
- current `jobId`, 허용 상태 전이, terminal first-wins를 적용한다.
- callback 실패와 live media 상태를 분리한다.

완료 게이트:

- [ ] 정상 `204`, 인증 `401`, payload `400`, session 없음 `404` 계약 테스트
- [ ] 동일 event 재전송은 상태를 중복 변경하지 않고 `204`
- [ ] raw JSON bytes가 달라지면 서명 실패
- [ ] timestamp가 정확히 허용 경계(±5분), 경계 밖, 미래인 경우 테스트
- [ ] secret/서명값 로그 노출 없음

### M2. LiveKit explicit dispatch와 멱등성

권장 커밋: `feat: LiveKit STT agent dispatch 연결`

- LiveKit dispatch port와 SDK adapter를 분리한다.
- metadata `{ contractVersion, sessionId, lessonId, instructorIdentity, correlationId }`를 직렬화한다.
- `sessionId + agentName` unique constraint 또는 동등한 원자적 멱등성을 구현한다.
- 라이브 시작 transaction commit 이후 CreateDispatch를 호출한다.
- CreateDispatch 성공을 STT 준비 완료로 해석하지 않는다.

완료 게이트:

- [ ] 동시 시작 요청에서도 dispatch 한 건
- [ ] metadata fixture가 Python parser와 동일
- [ ] SDK 오류 시 영상 시작은 유지되고 AI 상태만 degraded
- [ ] dispatch 성공 직후 DB 응답/네트워크 단절 시 ListDispatch 기반 재조정 테스트
- [ ] 실제 LiveKit에서 GPU worker에 job 전달 확인

### M3. Redis caption consumer와 원본 저장

권장 커밋: `feat: 실시간 자막 Redis Stream 소비`

- 앱 Redis의 `ai:captions:live`를 `spring-live` consumer group으로 읽는다.
- `caption.delta`, `caption.stream.completed` field를 검증한다.
- `eventId`와 `(sessionId, sequence)`를 멱등 저장한다.
- 선행 공백·문장부호를 보존하고 sequence gap을 기록한다.
- ACK는 DB commit 이후 수행한다.

완료 게이트:

- [ ] 실제 Redis 기반 consumer group/ACK/재시작 테스트
- [ ] duplicate, malformed entry, sequence gap 테스트
- [ ] poison entry가 무한 재처리로 정상 caption 소비를 막지 않는 정책과 테스트
- [ ] 다른 consumer group과 entry를 나눠 먹지 않음
- [ ] lag/pending/error metric과 구조화 로그

### M4. FE 실시간 자막 전달

권장 커밋: `feat: 세션 자막 실시간 전달`

- 저장된 live delta를 세션별 WebSocket/SSE 채널로 전달한다.
- 권한·세션 라우팅을 검증하고 다른 세션/사용자에게 누출하지 않는다.
- 재연결 시 저장된 sequence 이후를 복구하는 MVP 범위를 정한다.

완료 게이트:

- [ ] 세션 격리 계약 테스트
- [ ] delta 공백 보존
- [ ] 연결 종료가 Redis consumer를 중단하지 않음
- [ ] GPU→Redis→DB→FE end-to-end smoke

### M5. 종료 orchestration

권장 커밋은 transport ADR 확정 후 결정한다.

- Spring→Agent 입력 종료 transport와 bounded flush timeout을 먼저 ADR/CONTRACT에 확정한다.
- `caption.stream.completed.lastSequence`까지 저장된 뒤 Egress/room 종료를 진행한다.
- timeout/Agent 실패에도 core 종료는 계속하고 누락 범위를 기록한다.

완료 게이트:

- [ ] 정상 flush, timeout, GPU crash, Redis 지연 테스트
- [ ] terminal callback과 completed의 역할 혼동 없음
- [ ] 영상·채팅·녹화 종료가 AI 장애에 막히지 않음

### M6. 구형 실시간 STT PoC 제거

권장 커밋: `refactor: 구형 AI STT PoC 제거`

삭제 후보:

```text
ai/app/
ai/STT_test.txt
ai/docs/stt-app-overview.md
ai/docs/livekit-stt-api-notes.md
ai/docs/local-model-tuning-points.md
ai/CLAUDE.md
```

M0 판정 결과 루트 `ai/pyproject.toml`과 `ai/uv.lock`은 구형 PoC 전용이므로 삭제한다.
`ai/README.md`는 현재 서비스 안내로 교체하고 공통 Python 3.12 기준인 `.python-version`은 유지한다.
`ai/.env.example`은 realtime-agent가 부모 경로에서 읽으므로 유지한다.

완료 게이트:

- [x] 제품 코드와 실행 스크립트가 `ai/app`을 import/실행하지 않음
- [x] 삭제한 문서를 가리키는 잔존 링크 0건
- [x] `ai/realtime-agent` lint/test 재통과
- [x] `git ls-files ai/models ai/.env ai/.venv` 결과가 비어 있음
- [x] 저장소 로컬 secret pattern scan 통과(Private Key, AWS/GitHub/OpenAI/LiveKit credential 0건)

### M7. 구형 RAG PoC 제거

권장 커밋: `refactor: 구형 RAG PoC 제거`

삭제 후보:

```text
ai/RAG/
```

M7 수행 당시 CP3의 `ai-api`와 `ai-worker`가 미구현이었으므로 RAG PoC 삭제는 “마이그레이션 완료”가 아니라
“지원하지 않는 실험 코드 제거”다. 필요한 PPTX fixture나 실험 결과가 있다면 제품 코드로 복사하지
말고 목적·license·최소 크기를 확인해 새 tests/experiments 경로로 선별 이관한다.

M7 판정 결과 기존 sample PPTX/TXT와 실험 결과는 PoC 내부에서만 사용되고 제품 계약·테스트의
근거가 아니므로 보존하지 않는다. CP3에서는 출처와 목적이 명확한 최소 fixture를 새로 만든다.

완료 게이트:

- [x] RAG PoC를 운영 기능으로 사용하는 실행/배포 경로 없음
- [x] 보존할 fixture/실험 결과 없음
- [x] `ai/RAG` 참조는 로드맵과 ADR의 legacy 기록으로만 유지
- [x] 삭제 경로 역참조 0건과 현재 제품 테스트 통과

### M8. 운영 통합 완료

권장 커밋: `docs: EC2 AI 통합 검증 결과 기록`

- GPU/EC2 실제 환경에서 정상·중복·장애·종료 시나리오를 수행한다.
- sessionId로 dispatch, callback, Redis entry, DB, FE 로그가 연결되는지 확인한다.
- 미구현 CP3와 후속 운영 과제를 완료 항목과 분리한다.

## 권장 진행 순서

```text
M0-A → M0-B
          ├─→ M1 ─┐
          ├─→ M2 ─┼─→ M4 ─→ M8
          └─→ M3 ─┘

M5: 종료 transport ADR 확정 후 독립 진행
M6: realtime-agent 인수 + ai/app 외부 참조 0건 확인 후 진행
M7: RAG 운영 비사용 + 보존 자산 inventory 완료 후 진행
```

M6/M7은 M5에 의존하지 않는다. 각자의 gate가 충족되면 M1~M4와 독립적으로 진행할 수 있다. 삭제
커밋에는 기능 구현을 섞지 않는다. 각 커밋 전 코드 구조·중복성 reviewer와 테스트 적절성
reviewer의 검토를 받고, 발견 사항을 반영한 뒤 테스트를 다시 실행한다.
