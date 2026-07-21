from __future__ import annotations

from threading import Thread

import numpy as np


class NemotronStreamingASR:
    """Lazy Transformers adapter for nvidia/nemotron-3.5-asr-streaming-0.6b."""

    def __init__(self, model_id: str, language: str) -> None:
        self._model_id = model_id
        self._language = language
        self._processor = None
        self._model = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from transformers import AutoModelForRNNT, AutoProcessor

        self._processor = AutoProcessor.from_pretrained(self._model_id)
        self._model = AutoModelForRNNT.from_pretrained(self._model_id, device_map="auto")
        self._processor.set_num_lookahead_tokens(6)

    def transcribe_stream(self, pcm_int16: np.ndarray, input_sample_rate: int):
        self._ensure_loaded()
        from transformers import TextIteratorStreamer

        processor, model = self._processor, self._model
        assert processor is not None and model is not None
        if input_sample_rate != processor.feature_extractor.sampling_rate:
            raise ValueError("Nemotron adapter expects normalized 16 kHz PCM")
        audio = pcm_int16.astype(np.float32) / 32768.0
        first = processor(
            audio[: processor.num_samples_first_audio_chunk],
            sampling_rate=input_sample_rate,
            is_streaming=True,
            is_first_audio_chunk=True,
            language=self._language,
            return_tensors="pt",
        ).to(model.device, dtype=model.dtype)

        def features():
            yield first.input_features[:, : processor.num_mel_frames_first_audio_chunk, :]
            mel_index = processor.num_mel_frames_first_audio_chunk
            hop = processor.feature_extractor.hop_length
            n_fft = processor.feature_extractor.n_fft
            start = mel_index * hop - n_fft // 2
            while (end := start + processor.num_samples_per_audio_chunk) < audio.shape[0]:
                inputs = processor(
                    audio[start:end],
                    sampling_rate=input_sample_rate,
                    is_streaming=True,
                    is_first_audio_chunk=False,
                    language=self._language,
                    return_tensors="pt",
                ).to(model.device, dtype=model.dtype)
                yield inputs.input_features
                mel_index += processor.num_mel_frames_per_audio_chunk
                start = mel_index * hop - n_fft // 2

        streamer = TextIteratorStreamer(processor.tokenizer, skip_special_tokens=True)
        thread = Thread(target=model.generate, kwargs={**first, "input_features": features(), "streamer": streamer})
        thread.start()
        yield from streamer
        thread.join()
