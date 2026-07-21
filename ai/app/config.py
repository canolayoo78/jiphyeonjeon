from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    livekit_url: str = "ws://localhost:7880"
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    # API_KEY/SECRET이 없을 때 자체 토큰 발급 대신 그대로 쓸 기발급 토큰(원격 서버 등 테스트용).
    livekit_token: str = ""

    stt_room: str = "stt-test"
    agent_identity: str = "realtime-agent"
    # 비어 있으면 방의 모든 참가자 오디오 트랙을 구독한다.
    # 값이 있으면 해당 identity(예: 강사)의 오디오 트랙만 구독한다.
    agent_target_identity: str = ""

    log_level: str = "INFO"

    redis_url: str = "redis://localhost:6379/0"
    redis_stream_key_prefix: str = "stt"

    asr_model_id: str = "nvidia/nemotron-3.5-asr-streaming-0.6b"
    asr_language: str = "ko-KR"

<<<<<<< HEAD
    # CLOVA Speech 짧은 문장 인식 REST API (https://api.ncloud-docs.com/docs/ai-naver-clovaspeechrecognition)
    # X-NCP-APIGW-API-KEY-ID / X-NCP-APIGW-API-KEY 헤더로 인증한다.
    clova_speech_client_id: str = ""
    clova_speech_client_secret: str = ""
    clova_speech_lang: str = "Kor"

    # OpenAI Realtime API (스트리밍 음성 인식 비교용)
    openai_api_key: str = ""
    openai_realtime_model: str = "gpt-4o-realtime-preview"

=======
>>>>>>> df565f4701f43b2e34c42aa62f19a904c658f331

settings = Settings()
