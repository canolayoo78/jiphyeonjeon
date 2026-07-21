from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from typing import Protocol

import numpy as np

from app.stt.engine import SttStreamContext
from app.stt.providers.segmented import SegmentedStreamingEngine
from app.audio.segmentation import SpeechSegment


class NemotronRecognizer(Protocol):
    def transcribe_stream(self, pcm_int16: np.ndarray, input_sample_rate: int) -> Iterable[str]: ...


class NemotronStreamingEngine(SegmentedStreamingEngine):
    def __init__(
        self,
        model_id: str,
        language: str,
        *,
        recognizer_factory: Callable[[str, str], NemotronRecognizer] | None = None,
    ) -> None:
        super().__init__("nemotron")
        self._model_id = model_id
        self._language = language
        self._recognizer_factory = recognizer_factory or self._default_factory
        self._recognizer: NemotronRecognizer | None = None
        self._inference_lock = asyncio.Lock()

    async def _transcribe(
        self, segment: SpeechSegment, context: SttStreamContext
    ) -> AsyncIterator[str]:
        del context
        async with self._inference_lock:
            recognizer = await asyncio.to_thread(self._get_recognizer)
            samples = np.frombuffer(segment.pcm, dtype=np.int16)
            loop = asyncio.get_running_loop()
            chunks: asyncio.Queue[str | BaseException | None] = asyncio.Queue(maxsize=64)

            def produce() -> None:
                try:
                    for chunk in recognizer.transcribe_stream(samples, segment.sample_rate):
                        asyncio.run_coroutine_threadsafe(chunks.put(chunk), loop).result()
                except BaseException as exc:
                    asyncio.run_coroutine_threadsafe(chunks.put(exc), loop).result()
                finally:
                    asyncio.run_coroutine_threadsafe(chunks.put(None), loop).result()

            producer = asyncio.create_task(asyncio.to_thread(produce))
            try:
                while (chunk := await chunks.get()) is not None:
                    if isinstance(chunk, BaseException):
                        raise chunk
                    yield chunk
                await producer
            finally:
                if not producer.done():
                    producer.cancel()
                await asyncio.gather(producer, return_exceptions=True)

    def _get_recognizer(self) -> NemotronRecognizer:
        if self._recognizer is None:
            self._recognizer = self._recognizer_factory(self._model_id, self._language)
        return self._recognizer

    @staticmethod
    def _default_factory(model_id: str, language: str) -> NemotronRecognizer:
        try:
            from app.stt.nemotron_asr import NemotronStreamingASR
        except ImportError as exc:
            raise RuntimeError(
                "Nemotron dependencies are missing; run `uv sync --extra nemotron`"
            ) from exc
        return NemotronStreamingASR(model_id, language)
