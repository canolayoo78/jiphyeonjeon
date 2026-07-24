# PPTX integration fixtures

실제 PPTX ingestion smoke test용 파일을 이 디렉터리에 둔다.

- 기본 파일명: `sample-lecture.pptx`
- Git에 올릴 수 없는 자료라면 로컬에만 두고 테스트 환경변수
  `AI_WORKER_TEST_PPTX_PATH`로 절대경로를 지정한다.
- 개인정보·API key·사내 비공개 자료는 fixture로 커밋하지 않는다.

E4 테스트는 기본 파일이 없으면 명시적으로 skip하고, 실제 모델 smoke 완료 보고에는 사용한 파일명과
slide 수·chunk 수만 기록한다. 원문 전체는 로그에 남기지 않는다.
