# 공유 STT GPU runtime 설계와 실험 계획

> 상태: 실험 설계 · 결정 근거: [canola ADR-0019](../../decisions/canola/0019-shared-stt-gpu-runtime-experiment.md)
>
> 범위: LiveKit room job이 로컬 streaming STT 모델을 공유할 때의 격리, 정확도, GPU 용량,
> admission control. Redis payload와 Spring API 계약은 변경하지 않는다.

## 1. 결론과 현재 제약

같은 model revision과 dtype을 사용하는 방은 모델 가중치를 한 번만 GPU에 적재할 수 있다. 그러나
공유 가능한 것은 가중치이고, 다음 상태는 방마다 격리해야 한다.

- 정규화된 PCM과 미처리 remainder
- `streamId`, `sequence`, audio start/end timestamp
- streaming encoder cache와 decoder/RNNT state
- 미확정 hypothesis와 마지막으로 발행한 stable prefix
- VAD/endpointing 상태, 취소와 종료 상태

여러 방의 PCM을 시간축으로 이어 붙이는 것은 batching이 아니다. 올바른 batching은 각 방을 batch의
서로 다른 행에 두고 결과를 같은 위치의 `streamId`로 되돌리는 방식이다.

```text
잘못된 입력: [A 200 ms | B 200 ms | C 200 ms]  # 하나의 600 ms 음성
올바른 입력: [[A 200 ms], [B 200 ms], [C 200 ms]] # batch=3
```

CUDA는 tensor와 kernel을 실행한다. 요청 수집, padding/mask, state pack/unpack, 공정한 scheduling,
backpressure와 방별 결과 routing은 애플리케이션 또는 inference runtime의 책임이다. 방마다 CUDA
stream을 하나씩 만드는 것만으로 이 문제가 해결되지는 않는다.

현재 [realtime-agent entrypoint](../../../ai/realtime-agent/app/main.py)는 dispatch job마다 engine을
생성한다. [Nemotron adapter](../../../ai/realtime-agent/app/stt/nemotron_asr.py)는 첫 segment에서
`from_pretrained()`를 호출하고 단일 요청 `generate()`와 `TextIteratorStreamer`를 사용한다.
따라서 현재 구현은 다음을 아직 보장하지 않는다.

- 동일 가중치 1회 적재
- 방별 state를 유지한 진짜 streaming inference
- 서로 다른 방 요청의 stateful/continuous batching
- GPU별 동시 room admission control

## 2. 목표 구조

```text
LiveKit room jobs
  └─ RoomStreamSession(streamId)
       ├─ PCM normalizer / bounded input queue
       ├─ VAD and endpoint state
       ├─ model stream state handle
       └─ stable-prefix emitter
                  │ InferenceRequest
                  ▼
Process/Device SharedInferenceRuntime
  ├─ one loaded model per (modelRevision, dtype, device)
  ├─ fair bounded scheduler
  ├─ optional micro-batcher
  ├─ streamId -> model state mapping
  ├─ admission controller
  └─ GPU/latency/backlog metrics
```

### 수명주기

1. agent server 시작 시 모델을 로드하고 dummy audio로 warm-up한다.
2. warm-up 성공 후에만 worker readiness를 활성화한다.
3. dispatch는 model을 만들지 않고 `RoomStreamSession`과 state handle을 만든다.
4. room audio는 모델이 요구하는 frame/chunk 규격으로 누적한 뒤 request queue에 넣는다.
5. scheduler는 deadline과 공정성을 고려해 직렬 실행하거나 호환 가능한 요청만 batch한다.
6. 결과는 batch index가 아니라 함께 보관한 `streamId`와 `sequence`로 검증·routing한다.
7. room 종료 시 남은 audio와 stable text를 bounded timeout 안에 flush하고 room state만 해제한다.
8. 모델은 process 종료 또는 model revision 교체 때만 해제한다.

### 요청과 상태의 최소 내부 형태

```text
InferenceRequest
  streamId
  sequence
  audioStartMs / audioEndMs
  pcm or features
  validLength
  stateHandle
  deadlineAt

InferenceResult
  streamId
  sequence
  nextStateHandle
  hypothesis
  stablePrefix
  modelLatencyMs
```

이는 Python 내부 모델이며 공유 Redis 계약에 새 필드를 추가하자는 제안이 아니다.

## 3. 끊김과 정확도 보존

다음 경계를 혼동하지 않는다.

| 경계 | 목적 | 상태 초기화 |
|---|---|---|
| inference chunk | bounded latency와 batching | 하지 않음 |
| VAD utterance | 발화 final 판단 | 모델 capability에 따라 decoder만 선택적으로 |
| LiveKit session | 강의 시작·종료 | 전체 stream state 생성·해제 |

### stateful streaming을 지원하는 경우

`chunk N + state N → hypothesis + state N+1`로 이어간다. 고정 chunk로 잘라도 encoder/decoder
cache와 lookahead가 문맥을 보존한다. 이 경로에서는 임의 overlap을 중복 적용하지 않는다.

### 독립 segment 추론만 가능한 경우

segment 앞뒤에 제한된 overlap을 두고 timestamp/token alignment로 중복을 제거한다. 이 방식은
stateful streaming과 동일하다고 부르지 않으며, 경계 CER·전문용어 recall을 별도로 측정한다.

### append-only delta

모델의 전체 hypothesis는 미래 audio에 따라 바뀔 수 있다. 외부에는 이전 hypothesis와 비교해
여러 step 동안 변하지 않은 prefix 또는 provider가 final로 보장한 prefix만 발행한다. unstable
suffix를 먼저 발행한 뒤 수정 이벤트 없이 고치는 방식은 금지한다. stable-prefix 대기 시간도
자막 지연에 포함한다.

## 4. 실제 구현 후보

| 후보 | 구현 가능성 | 장점 | 주요 위험 | 용도 |
|---|---|---|---|---|
| A. room별 모델 | 현재 가능 | 격리 단순 | 가중치 중복, OOM | 비교 기준만 |
| B. 공유 모델 + 직렬 queue | 높음 | 가중치 1회, 구현 단순 | head-of-line blocking | 첫 운영 후보 |
| C. 공유 모델 + micro-batch | 미검증 | 높은 GPU 처리량 가능 | state pack, 길이·endpoint 차이, API 미지원 | spike 대상 |
| D. 별도 inference server | 높음, 연동 비용 있음 | GPU 수명주기·확장 격리 | RPC 지연, 새 운영 구성 | C 실패/확장 시 |

중요한 검증 질문은 “PyTorch가 batch tensor를 계산할 수 있는가”가 아니라 다음이다.

1. 선택한 Nemotron revision이 streaming state를 외부에서 생성·전달·회수할 API를 제공하는가?
2. 서로 다른 stream state를 batch로 pack/unpack할 수 있는가?
3. `generate()`가 batch 중 일부 stream의 종료와 나머지 stream의 계속 실행을 지원하는가?
4. 지원하지 않는다면 encoder step과 RNNT decode step을 직접 호출할 안정된 public API가 있는가?
5. custom loop가 upstream revision 변경과 정확도 회귀를 감당할 만큼 단순한가?

하나라도 부정적이면 C를 보류하고 B로 correctness를 확보한 뒤 D 또는 다른 serving runtime/model을
평가한다. private API monkey patch는 운영 후보로 채택하지 않는다.

## 5. 용량 산정

```text
M_fixed  = model weights + CUDA context + allocator reserve + inference workspace
M_stream = encoder/decoder state + feature/audio buffers + temporary batch share

N_vram = floor((physicalVram * 0.85 - M_fixed) / M_streamPeak)
N_safe = min(N_vram, N_compute, N_latency, N_quality) * safetyFactor
```

`M_stream`은 이론값 대신 동시 스트림 N을 올리며 측정한 peak 기울기를 사용한다. allocator reserved와
실제 allocated를 모두 기록한다. 최종 `maxActiveStreams`는 안정적으로 통과한 최대 동시 수의
70~80%로 시작하고 운영 metric으로 조정한다.

## 6. 실험 환경 고정

실험 전에 다음 manifest를 결과 디렉터리에 기록한다.

- GPU 모델, VRAM, driver, CUDA, OS
- Python, PyTorch, Transformers, Accelerate revision
- model ID, exact revision/commit, dtype, quantization, language, lookahead
- VAD mode, chunk/segment/overlap, sample rate
- scheduler 후보, batching window, max batch, queue limit
- warm-up 횟수, seed, 측정 시간, power mode
- dataset ID/hash와 transcript 정답 revision

결과를 본 뒤 성공 기준을 바꾸지 않도록 목표 GPU와 지연 예산도 실행 전에 고정한다.

## 7. 평가 데이터셋

최소 다음 세트를 동일 16 kHz mono fixture로 준비한다.

1. 깨끗한 한국어 강의 음성
2. PPT/개발/AI 전문용어와 영문 혼용
3. 빠른 발화, 긴 무음, 짧은 망설임, 문장 중간 pause
4. WebRTC 수준의 packet gap/jitter를 재현한 음성
5. 30분 이상 장시간 음성
6. 서로 내용과 화자가 명확히 다른 isolation 전용 room 음성

원본 transcript, 단어 또는 글자 timestamp가 있으면 함께 보존한다. 훈련 데이터와 겹치는지 알 수
없으면 결과에 명시한다.

## 8. 단계별 실험

### E0. 현재 상태와 계측 확보

- 모델 load 전, load 후, warm-up 후 VRAM/RSS를 기록한다.
- 한 room의 CER/WER, 전문용어 recall, first stable delta, final latency, RTF를 기록한다.
- 현재 job 2개가 동일 GPU에서 모델을 중복 적재하는지 process별 VRAM으로 확인한다.

**통과 조건:** 재실행 가능한 명령, manifest, raw JSONL/CSV와 기준 transcript가 남는다.

### E1. 공유 가중치 + 단일 room 동등성

- process-scoped runtime에 모델을 한 번만 로드한다.
- 기존 adapter와 공유 runtime으로 같은 음성을 각각 3회 실행한다.
- transcript, event ordering, flush/completion과 VRAM을 비교한다.

**통과 조건:** 출력 품질이 E0 허용 범위 안이고 두 번째 room 생성 시 가중치 크기만큼 VRAM이
증가하지 않는다.

### E2. 두 room 격리

- 서로 다른 화자/문장의 A와 B를 동시에 실시간 속도로 주입한다.
- 시작 시각을 어긋나게 하고 pause, 취소, 재접속을 섞는다.
- 모든 result의 `(streamId, sequence)`와 transcript를 검증한다.

**통과 조건:** 교차 문구, state 재사용, sequence 역전, 취소 전파가 각각 0건이다.

### E3. chunk·경계 정확도

다음 matrix를 단일 room에서 먼저 비교한다.

| 변수 | 후보 |
|---|---|
| 처리 방식 | stateful chunk / independent segment+overlap |
| chunk | 모델 native, 100, 200, 400 ms |
| batching wait | 0, 10, 20, 40 ms |
| VAD silence | 300, 500, 800 ms |
| overlap | 0, 100, 200 ms — independent 방식만 |

문장 경계 CER, 경계 누락·중복률, stable-prefix 지연을 별도로 계산한다.

**통과 조건:** ADR-0019 품질 게이트를 만족하면서 가장 짧은 지연의 조합을 선택한다.

### E4. 동시성 및 micro-batching 가능성

- B(직렬)와 C(지원될 때만 batch)를 `1, 2, 4, 8, ...` room으로 비교한다.
- 모든 room이 계속 발화하는 worst case와 실제 발화 duty cycle 두 부하를 모두 실행한다.
- 각 단계는 warm-up 뒤 최소 15분, 목표 후보는 60분 이상 유지한다.
- room 시작을 동시에 몰아 모델 load/batch burst도 검증한다.

**수집:** active streams, batch size, queue wait, inference latency, first/final p50/p95/p99, RTF,
backlog seconds, GPU utilization/power/temperature, allocated/reserved/peak VRAM, CPU/RSS.

**중단:** OOM, backlog 단조 증가, p99 timeout, 교차 오염, 품질 게이트 실패.

### E5. overload와 장애

- `maxActiveStreams + 1` dispatch
- queue full, 느린 room, room 취소, LiveKit disconnect
- model exception, worker SIGTERM, Redis 지연
- 장시간 실행 중 새로운 room의 입퇴장 반복

**통과 조건:** OOM 대신 명시적 admission rejection/degraded가 발생하고 기존 room의 영상·채팅과
다른 STT stream이 유지된다. 종료 후 state, task, VRAM이 기준선으로 돌아온다.

### E6. 운영 후보 선택

후보별 결과를 다음 표로 비교하고 후속 ADR에서 하나를 채택한다.

| 후보 | max safe rooms/GPU | CER | term recall | first delta p95 | final p95 | peak VRAM | 장애 격리 | 복잡도 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| B |  |  |  |  |  |  |  |  |
| C |  |  |  |  |  |  |  |  |
| D |  |  |  |  |  |  |  |  |

## 9. 실험 산출물과 구현 순서

권장 산출물 위치는 `ai/realtime-agent/benchmarks/shared-runtime/`이며 대용량 음원과 model weight는
Git에 넣지 않는다.

```text
shared-runtime/
  README.md                 # 재현 명령
  manifest.example.yaml
  scenarios.yaml
  run_load.py
  evaluate_quality.py
  results/                  # 작은 요약만 commit
```

구현은 다음 순서로 제한한다.

1. metric과 E0 harness
2. process-scoped model lifecycle과 readiness
3. `RoomStreamSession` 격리 및 bounded 직렬 scheduler(B)
4. admission control과 overload 동작
5. E0~E3 통과 후에만 micro-batch spike(C)
6. E4~E6 결과와 후속 채택 ADR

## 10. 필수 관측 신호

- `stt_active_streams{model,device}`
- `stt_admission_rejected_total{reason}`
- `stt_inference_queue_depth`, `stt_backlog_seconds`
- `stt_batch_size`, `stt_queue_wait_ms`, `stt_inference_ms`
- `stt_first_stable_delta_ms`, `stt_utterance_final_ms`
- `stt_stream_failures_total{stage}`
- process RSS, GPU allocated/reserved/peak VRAM, utilization

로그에는 `sessionId` 또는 내부 `streamId`, sequence, model revision, batch ID를 넣되 PCM과 credential은
기본 로그에 남기지 않는다.

## 11. 완료 조건

이 작업은 문서나 singleton 코드만으로 완료되지 않는다.

- E0~E6 raw result와 재현 명령이 존재한다.
- 선택 후보와 탈락 근거를 후속 ADR에 기록한다.
- `maxActiveStreams`, queue, timeout과 overload 정책이 설정으로 고정된다.
- 방별 격리·순서·취소·flush 테스트와 실제 GPU soak 결과가 통과한다.
- 공유 Redis 계약이 바뀌면 `CONTRACT.md`와 Python/Spring 계약 테스트를 같은 변경에서 갱신한다.

