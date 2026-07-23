# AI service contracts

Java와 Python AI 서비스가 같은 payload를 검증하기 위한 schema와 fixture의 위치다.

- `schemas/`: 공유 경계를 정본화한 machine-readable schema
- `fixtures/`: 정상, 오류, 중복, 경계값 payload

E1에서는 디렉터리의 책임만 고정한다. 실제 계약 파일은 E2에서 `docs/CONTRACT.md`와
`docs/ai/AI-BACKEND-INTEGRATION.md`를 기준으로 추가하며, Python 서비스의 업무 코드를 이 경로에
넣지 않는다.
