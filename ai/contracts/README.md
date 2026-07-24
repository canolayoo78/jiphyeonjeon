# AI service contracts

Java와 Python AI 서비스가 같은 payload를 검증하기 위한 schema와 fixture를 둔다.
`docs/CONTRACT.md`가 사람을 위한 정본이며 이 디렉터리는 계약을 실행 가능하게 검증하는 E2 산출물이다.

- `schemas/`: 공유 경계를 정의한 JSON Schema Draft 2020-12
- `fixtures/`: Spring과 Python이 함께 검증할 대표 payload
- material job: `MATERIAL_INDEX|MATERIAL_DELETE`; 두 작업 모두 원본 위치 `inputRef` 필수
- job status: 성공 또는 실패 terminal callback만 허용하며 실패에만 `error` 필수
- RAG Q&A: 요청과 `answer.delta|done|insufficient|error` SSE event 검증
- Spring 도메인 ID `courseId|lessonId|materialId`: JSON UUID 문자열. AI DB에는 native `uuid` 저장

RabbitMQ exchange/queue/routing key와 retry/DLQ는 E4에서 확정한다. schema 변경은 정본 문서와 fixture,
그리고 영향을 받는 producer·consumer 서비스의 계약 테스트를 같은 커밋에서 함께 바꾼다.
