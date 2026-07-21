from app.stt.engine import SttStreamContext
from app.stt.providers.nemotron import NemotronStreamingEngine
from app.audio.segmentation import SpeechSegment


class FakeRecognizer:
    def transcribe_stream(self, pcm_int16, input_sample_rate):
        assert pcm_int16.dtype.name == "int16"
        assert input_sample_rate == 16_000
        return iter(["강의", " 시작합니다"])


async def test_nemotron_adapter_preserves_model_chunks() -> None:
    engine = NemotronStreamingEngine(
        "model", "ko-KR", recognizer_factory=lambda _model, _language: FakeRecognizer()
    )
    segment = SpeechSegment(b"\x00\x00" * 320, 16_000, 0, 20)
    deltas = [text async for text in engine._transcribe(
        segment, SttStreamContext("session-1", "instructor:1")
    )]
    assert deltas == ["강의", " 시작합니다"]
