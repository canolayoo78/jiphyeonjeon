# CP 구현 로드맵 — LiveClass AI

> 📍 하네스 개요: [harness/README.md](harness/README.md) · 확정 아키텍처: [architecture.md](architecture.md) · 계약: [CONTRACT.md](CONTRACT.md)
>
> 확정 아키텍처를 **착수 순서·의존성·역할**로 변환한 것. (구 [ROADMAP.md](ROADMAP.md)는 대체됨)

## 원칙
- **증분 "되는데까지"**: 각 CP는 **독립적으로 완성·데모 가능**. 중간에 멈춰도 그 지점까지 온전한 제품.
- **리스크 front-load**: 제품 생사를 가르는 가정(한국어 STT)은 **스파이크로 먼저 검증**.
- **두 트랙 병렬**: VOD 트랙(제품 핵심)과 Live 트랙(공식 필수)을 CP0 이후 나눠 진행 → CP6에서 수렴.

## 의존성 그래프

```mermaid
flowchart LR
  SPIKE["STT 한국어 스파이크"] -.feeds.-> CP1
  SPIKE -.feeds.-> CP4
  INFRA["LiveKit self-host 구성<br/>(Docker Compose)"] -.enables.-> CP3
  CP0["CP0<br/>인증·세션 CRUD"] --> CP1["CP1<br/>VOD 자막"]
  CP0 --> CP3["CP3<br/>라이브 미디어·채팅"]
  CP1 --> CP2["CP2<br/>VOD 용어·근거 ★제품핵심"]
  CP3 --> CP4["CP4<br/>라이브 자막"]
  CP4 --> CP5["CP5<br/>되감기·보강"]
  CP2 --> CP6["CP6<br/>전체 수렴"]
  CP5 --> CP6
```

- **VOD 트랙**: CP1 → CP2 (라이브 인프라 없이 제품 핵심 증명)
- **Live 트랙**: CP3 → CP4 → CP5 (실시간)
- **선행/병렬**: STT 스파이크(→CP1·CP4), LiveKit 인프라(→CP3)
- **안전 데모 지점**: **CP2**(제품 핵심), **CP3**(라이브 필수)

## CP별 상세

| CP | 목표 | 주요 작업 | 컴포넌트 | 계약·자물쇠 |
|---|---|---|---|---|
| **CP0** | 인증 + 세션 CRUD | 로그인·JWT·회원, `session`·`session_participant` 도메인, 세션 생성/목록/입장, FE 라우팅·인증 흐름 | React·Spring·Postgres | §2 상태코드 계약 테스트 |
| **CP1** | VOD 자막 | PDF 업로드·`material_version`, 녹화 강의 배치 STT → `transcript_segment`, 타임라인 플레이어 | +Python(배치 STT)·MinIO | §3-1 자막 스키마 |
| **CP2** ★ | VOD 용어·근거(RAG) | 자료·자막 임베딩(pgvector), 용어 감지, 클릭 시 근거(자료 페이지+자막) 설명 | +pgvector·LLM Gateway | RAG 근거 인용 강제 |
| **CP3** | 라이브 미디어·채팅 | LiveKit self-host, 토큰 발급, 그룹 화상 구독, Spring WS 채팅 | +LiveKit·Redis | §3-3 WS·§3-4 토큰 |
| **CP4** | 라이브 자막 | 스트리밍 STT(Agent), Redis Streams→Spring→WS partial 자막, 세션 시계 t0 | Python Agent·Redis Streams | 세션 상대 ms 정렬 |
| **CP5** | 되감기·보강 | Egress HLS→MinIO, seek 시 그 구간 교정 자막·호버, 지평선 | +Egress | 좌표계 단일 불변식 |
| **CP6** | 전체 수렴 | 2-pass 교정, 구조 요약, 개인 Q&A(비공개), 재접속 catch-up | 전체 | §3-2 Q&A 비공개 |

## 역할·트랙 배분 (예시, [CONTRACT §4](CONTRACT.md#4-기능--오너-맵-cp-기준) 오너맵과 동기화)

| 트랙 | 담당 영역 | 관련 CP |
|---|---|---|
| 인증·세션 (FE+BE) | 로그인·세션 CRUD·입장 | CP0 |
| VOD·자막·RAG (Python+BE) | 배치 STT·임베딩·근거 | CP1·CP2 |
| 라이브 미디어 (인프라+BE+FE) | LiveKit self-host·토큰·채팅 | CP3 |
| AI 파이프라인 (Python) | 스트리밍 STT·요약·Q&A | CP4·CP6 |
| FE 공용·플레이어 | HLS 플레이어·자막 렌더·되감기 UI | CP1·CP5 |
| 인프라/DevOps | Docker Compose(LiveKit·Redis·Egress·Postgres·MinIO) | 선행→CP3 |

> **선행 스파이크(팀 1~2명, Week1 병렬)**: 한국어 강의 샘플로 STT 공급자 bake-off(전문용어 recall·latency·비용) — 결과가 CP1·CP4 설계를 좌우.

## 착수 순서 요약
1. (병렬) **STT 스파이크** + **LiveKit 인프라 구성** 착수
2. **CP0** 전원 기반 — 이게 있어야 두 트랙이 갈라짐
3. VOD 트랙(CP1→CP2)·Live 트랙(CP3→CP4→CP5) **병렬**
4. **CP6** 수렴

## 열린 항목 (CP 착수 직전 상세 설계)
- 세션 시계 변환 기준점(LiveKit 트랙 타임스탬프→세션 t) — CP4 직전
- Python↔Spring 메시지 스키마 상세 — CP1/CP4 직전
- RAG 근거 검증 메커니즘·임베딩 모델 — CP2 직전
