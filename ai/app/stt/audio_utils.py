"""여러 STT 엔진(nemotron/clova/gpt_realtime)이 공유하는 오디오 변환 헬퍼."""
import numpy as np
import torch
import torchaudio
from livekit import rtc


def frame_to_mono16k_pcm(frame: rtc.AudioFrame, target_sample_rate: int = 16000) -> bytes:
    """LiveKit 프레임을 mono int16 PCM으로, 필요하면 target_sample_rate로 리샘플해 반환."""
    samples = np.frombuffer(bytes(frame.data), dtype=np.int16)
    if frame.num_channels > 1:
        samples = samples.reshape(-1, frame.num_channels).mean(axis=1).astype(np.int16)
    if frame.sample_rate != target_sample_rate:
        waveform = torch.from_numpy(samples.astype(np.float32) / 32768.0).unsqueeze(0)
        waveform = torchaudio.functional.resample(waveform, frame.sample_rate, target_sample_rate)
        samples = (waveform.squeeze(0).numpy() * 32768.0).astype(np.int16)
    return samples.tobytes()


def resample_pcm16(samples: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    """int16 PCM numpy 배열을 다른 sample rate로 리샘플(예: VAD 세그먼트 16kHz -> OpenAI Realtime 24kHz)."""
    if from_rate == to_rate:
        return samples
    waveform = torch.from_numpy(samples.astype(np.float32) / 32768.0).unsqueeze(0)
    waveform = torchaudio.functional.resample(waveform, from_rate, to_rate)
    return (waveform.squeeze(0).numpy() * 32768.0).astype(np.int16)
