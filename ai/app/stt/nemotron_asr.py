"""nemotron-3.5-asr-streaming-0.6b 래퍼.

세그먼트별(청크 생성 로직은 공식 모델카드
https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b 의 스트리밍 예제를 그대로
따른다 — mel-frame 경계를 손으로 계산하는 부분이라 임의로 바꾸면 깨지기 쉽다) 스트리밍
추론을 수행해 완성된 텍스트를 반환한다. 모델 로드는 최초 호출 시 1회만 한다(지연 로드).
"""
from threading import Thread

import numpy as np
import torch
import torchaudio
from transformers import AutoModelForRNNT, AutoProcessor, TextIteratorStreamer


class NemotronStreamingASR:
    def __init__(self, model_id: str, language: str) -> None:
        self._model_id = model_id
        self._language = language
        self._processor = None
        self._model = None

    def _ensure_loaded(self):
        if self._model is not None:
            return
        print(f"[asr] {self._model_id} 로드 중... (최초 실행 시 다운로드로 시간이 걸릴 수 있음)")
        self._processor = AutoProcessor.from_pretrained(self._model_id)
        self._model = AutoModelForRNNT.from_pretrained(self._model_id, device_map="auto")
        self._processor.set_num_lookahead_tokens(6)
        print(f"[asr] 로드 완료. streaming latency ~= {self._processor.streaming_latency_ms}ms, "
              f"모델 기대 sample_rate = {self.sample_rate}")

    @property
    def sample_rate(self) -> int:
        self._ensure_loaded()
        return self._processor.feature_extractor.sampling_rate

    def transcribe(self, pcm_int16: np.ndarray, input_sample_rate: int) -> str:
        """pcm_int16: mono int16 PCM 샘플 배열(webrtcvad가 만든 세그먼트).
        모델이 기대하는 sample_rate와 다르면 여기서 리샘플한다."""
        self._ensure_loaded()

        audio = pcm_int16.astype(np.float32) / 32768.0
        if input_sample_rate != self.sample_rate:
            waveform = torch.from_numpy(audio).unsqueeze(0)
            waveform = torchaudio.functional.resample(waveform, input_sample_rate, self.sample_rate)
            audio = waveform.squeeze(0).numpy()

        return "".join(self._stream_chunks(audio))

    def transcribe_stream(self, pcm_int16: np.ndarray, input_sample_rate: int):
        """transcribe()와 동일하지만 완성된 문자열을 한 번에 반환하지 않고, 모델이
        내놓는 텍스트 조각을 생기는 대로 yield한다 — 실시간으로 늘어나는 자막용."""
        self._ensure_loaded()

        audio = pcm_int16.astype(np.float32) / 32768.0
        if input_sample_rate != self.sample_rate:
            waveform = torch.from_numpy(audio).unsqueeze(0)
            waveform = torchaudio.functional.resample(waveform, input_sample_rate, self.sample_rate)
            audio = waveform.squeeze(0).numpy()

        yield from self._stream_chunks(audio)

    def _stream_chunks(self, audio: np.ndarray):
        processor, model = self._processor, self._model
        sampling_rate = self.sample_rate

        first_chunk_inputs = processor(
            audio[: processor.num_samples_first_audio_chunk],
            sampling_rate=sampling_rate,
            is_streaming=True,
            is_first_audio_chunk=True,
            language=self._language,
            return_tensors="pt",
        )
        first_chunk_inputs = first_chunk_inputs.to(model.device, dtype=model.dtype)

        def input_features_generator():
            yield first_chunk_inputs.input_features[:, : processor.num_mel_frames_first_audio_chunk, :]

            mel_frame_idx = processor.num_mel_frames_first_audio_chunk
            hop_length = processor.feature_extractor.hop_length
            n_fft = processor.feature_extractor.n_fft

            start_idx = mel_frame_idx * hop_length - n_fft // 2
            while (end_idx := start_idx + processor.num_samples_per_audio_chunk) < audio.shape[0]:
                inputs = processor(
                    audio[start_idx:end_idx],
                    sampling_rate=sampling_rate,
                    is_streaming=True,
                    is_first_audio_chunk=False,
                    language=self._language,
                    return_tensors="pt",
                )
                inputs = inputs.to(model.device, dtype=model.dtype)
                yield inputs.input_features

                mel_frame_idx += processor.num_mel_frames_per_audio_chunk
                start_idx = mel_frame_idx * hop_length - n_fft // 2

        streamer = TextIteratorStreamer(processor.tokenizer, skip_special_tokens=True)
        generate_kwargs = {
            **first_chunk_inputs,
            "input_features": input_features_generator(),
            "streamer": streamer,
        }
        thread = Thread(target=model.generate, kwargs=generate_kwargs)
        thread.start()

        for text_chunk in streamer:
            yield text_chunk

        thread.join()
