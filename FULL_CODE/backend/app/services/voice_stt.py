"""Backend Speech-to-Text service for Web Audio processed 16kHz PCM/WAV streams."""
from __future__ import annotations

import io
import math
import re
import threading
import wave
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any, Optional

import numpy as np

from app.core.config import BACKEND_DIR
from app.services.voice_vocab import CatalogueVoiceVocabulary, normalize_spoken_transcript

WHISPER_DOWNLOAD_ROOT = BACKEND_DIR / "models" / "whisper"

KNOWN_WHISPER_HALLUCINATIONS = {
    "thank you",
    "thanks for watching",
    "thank you for watching",
    "you",
    "bye",
    "goodbye",
    "subtitles by",
    "amara.org",
    "mbc",
    "...",
}

ALLOWED_SHORT_NAV_COMMANDS = {
    "home",
    "compare",
    "reset",
    "back",
    "stop",
}

IGNORED_STANDALONE_FILLERS = {
    "hi",
    "hello",
    "hey",
    "ok",
    "okay",
    "yeah",
    "yes",
    "no",
    "wait",
    "sorry",
    "thanks",
    "thank",
    "hmm",
    "uh",
    "um",
    "bye",
    "please",
    "achha",
    "haan",
}

NOISE_TAG_RE = re.compile(r"^[\[(].*[\])]$")
HAS_ALNUM_RE = re.compile(r"[A-Za-z0-9\u0900-\u097F]")
ALPHA_GARBAGE_TOKEN_RE = re.compile(r"^(?=.*[a-zA-Z])(?=.*\d)[a-zA-Z0-9]{4,}$")


@dataclass
class AudioQualityMetrics:
    duration_ms: float
    sample_rate: int
    rms: float
    peak: float
    noise_floor_rms: float
    estimated_snr: float
    active_speech_ms: float
    speech_band_ratio: float
    presence_to_boom_ratio: float
    modulation_cv: float
    zcr: float


def decode_wav_to_16k_mono(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    """Decode RIFF/WAVE bytes into float32 mono samples resampled to 16000 Hz."""
    if len(wav_bytes) < 44:
        raise ValueError("Audio payload too small to be a valid WAV file.")
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_rate < 8000 or sample_rate > 96000:
        raise ValueError(f"Unsupported sample rate: {sample_rate}")
    if sampwidth == 2:
        pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        pcm = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        pcm = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth}")

    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)

    if sample_rate != 16000 and len(pcm) > 0:
        target_len = max(1, int(round(len(pcm) * 16000.0 / sample_rate)))
        x_old = np.linspace(0.0, 1.0, num=len(pcm), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        pcm = np.interp(x_new, x_old, pcm).astype(np.float32)
        sample_rate = 16000

    return pcm, sample_rate


def analyze_audio_quality(samples: np.ndarray, sample_rate: int = 16000) -> AudioQualityMetrics:
    """Assess proximity, SNR, spectral presence-to-boom ratio, and speech modulation."""
    if len(samples) == 0:
        return AudioQualityMetrics(0.0, sample_rate, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    duration_ms = (len(samples) / float(sample_rate)) * 1000.0
    rms = float(np.sqrt(np.mean(samples * samples)))
    peak = float(np.max(np.abs(samples)))

    signs = np.signbit(samples)
    zcr = float(np.mean(signs[1:] != signs[:-1])) if len(samples) > 1 else 0.0

    frame_len = max(160, int(sample_rate * 0.02))
    n_frames = max(1, len(samples) // frame_len)
    trimmed = samples[: n_frames * frame_len].reshape(n_frames, frame_len)
    frame_rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))

    noise_floor_rms = float(np.percentile(frame_rms, 25)) if n_frames >= 4 else float(np.min(frame_rms))
    speech_thresh = max(0.0035, noise_floor_rms * 1.85)
    active_mask = frame_rms >= speech_thresh
    active_frames = int(np.sum(active_mask))
    active_speech_ms = active_frames * (frame_len / float(sample_rate)) * 1000.0

    active_rms = float(np.mean(frame_rms[active_mask])) if active_frames > 0 else rms
    estimated_snr = active_rms / max(noise_floor_rms, 1e-4)

    # Syllabic amplitude modulation coefficient across whole capture
    mean_frame_rms = float(np.mean(frame_rms))
    modulation_cv = float(np.std(frame_rms) / mean_frame_rms) if mean_frame_rms > 1e-5 else 0.0

    focus_samples = trimmed[active_mask].reshape(-1) if active_frames > 0 else samples
    if len(focus_samples) >= 256:
        window = np.hanning(len(focus_samples)).astype(np.float32)
        spectrum = np.abs(np.fft.rfft(focus_samples * window)) ** 2
        freqs = np.fft.rfftfreq(len(focus_samples), d=1.0 / sample_rate)
        total_energy = float(np.sum(spectrum)) + 1e-12
        band_energy = float(np.sum(spectrum[(freqs >= 110.0) & (freqs <= 4000.0)]))
        presence_energy = float(np.sum(spectrum[(freqs >= 700.0) & (freqs <= 3400.0)]))
        boom_energy = float(np.sum(spectrum[(freqs >= 130.0) & (freqs <= 420.0)])) + 1e-12
        speech_band_ratio = band_energy / total_energy
        presence_to_boom_ratio = presence_energy / boom_energy
    else:
        speech_band_ratio = 0.0
        presence_to_boom_ratio = 0.0

    return AudioQualityMetrics(
        duration_ms=round(duration_ms, 1),
        sample_rate=sample_rate,
        rms=round(rms, 5),
        peak=round(peak, 5),
        noise_floor_rms=round(noise_floor_rms, 5),
        estimated_snr=round(estimated_snr, 2),
        active_speech_ms=round(active_speech_ms, 1),
        speech_band_ratio=round(speech_band_ratio, 3),
        presence_to_boom_ratio=round(presence_to_boom_ratio, 3),
        modulation_cv=round(modulation_cv, 3),
        zcr=round(zcr, 4),
    )


def validate_transcript_clarity(
    text: str,
    avg_logprob: float,
    no_speech_prob: float,
    compression_ratio: float,
) -> tuple[bool, float, Optional[str]]:
    """Reject empty, noisy, distant low-confidence, or non-command fragments."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned or not HAS_ALNUM_RE.search(cleaned):
        return False, 0.0, "No clear speech detected — please speak closer to the microphone."

    lowered = cleaned.lower().strip(" .,!?\t\n")
    if NOISE_TAG_RE.match(cleaned) or lowered in KNOWN_WHISPER_HALLUCINATIONS:
        return False, 0.0, "Background noise filtered out — no spoken command detected."

    confidence = max(0.0, min(1.0, math.exp(max(-4.0, avg_logprob)) * max(0.0, 1.0 - no_speech_prob)))

    if no_speech_prob > 0.72:
        return False, round(confidence, 3), "Could not recognise speech — please try again."
    if avg_logprob < -1.35 or confidence < 0.30:
        return False, round(confidence, 3), "Could not recognise speech — please try again."
    if compression_ratio > 2.45:
        return False, round(confidence, 3), "Repetitive background noise ignored — please repeat."

    tokens = [re.sub(r"[^a-z0-9\u0900-\u097F]", "", t) for t in lowered.split()]
    tokens = [t for t in tokens if t]
    if not tokens:
        return False, round(confidence, 3), "No clear speech detected."

    if len(tokens) == 1:
        tok = tokens[0]
        if tok in IGNORED_STANDALONE_FILLERS:
            return False, round(confidence, 3), "Background filler ignored — speak a full navigation command."
        if tok in ALLOWED_SHORT_NAV_COMMANDS:
            return True, round(confidence, 3), None
        if ALPHA_GARBAGE_TOKEN_RE.match(tok) and confidence < 0.88:
            return False, round(confidence, 3), "Background fragment ignored — please speak a complete command."
        if len(tok) < 4 or confidence < 0.62:
            return False, round(confidence, 3), "Isolated word ignored — please speak a clear command."

    return True, round(confidence, 3), None


class ProcessedAudioSttService:
    """Thread-safe offline Whisper STT service consuming processed Web Audio PCM."""

    def __init__(self, model_size: str = "base", download_root: Path = WHISPER_DOWNLOAD_ROOT):
        self.model_size = model_size
        self.download_root = download_root
        self._model: Any = None
        self._lock = threading.Lock()
        self._load_error: Optional[str] = None
        self.vocab: Optional[CatalogueVoiceVocabulary] = None

    def bind_catalogue(self, catalogue: Any) -> None:
        self.vocab = CatalogueVoiceVocabulary(catalogue)

    def warm_up(self) -> bool:
        try:
            self._get_model()
            return True
        except Exception:
            return False

    def is_model_cached(self) -> bool:
        return self.download_root.is_dir() and any(self.download_root.rglob("model.bin"))

    def _get_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from faster_whisper import WhisperModel  # type: ignore

                self.download_root.mkdir(parents=True, exist_ok=True)
                self._model = WhisperModel(
                    self.model_size,
                    device="cpu",
                    compute_type="int8",
                    download_root=str(self.download_root),
                    local_files_only=self.is_model_cached(),
                )
                self._load_error = None
                return self._model
            except Exception as exc:
                self._load_error = str(exc)
                raise

    def status(self) -> dict[str, Any]:
        cached = self.is_model_cached()
        return {
            "available": self._model is not None or cached,
            "loaded": self._model is not None,
            "model_cached": cached,
            "vocab_bound": self.vocab is not None,
            "vocab_brands": len(self.vocab.brands) if self.vocab else 0,
            "engine": f"faster-whisper-{self.model_size}",
            "error": self._load_error,
        }

    def transcribe_wav_bytes(
        self,
        wav_bytes: bytes,
        language: Optional[str] = None,
        mode: str = "auto",
    ) -> dict[str, Any]:
        t_start = time.perf_counter()
        samples, sample_rate = decode_wav_to_16k_mono(wav_bytes)
        metrics = analyze_audio_quality(samples, sample_rate)

        if metrics.duration_ms < 160.0:
            return {
                "ok": False,
                "unclear": True,
                "transcript": "",
                "confidence": 0.0,
                "language": language or "auto",
                "reason": "Could not recognise speech — please try again.",
                "metrics": metrics.__dict__,
            }

        # Pre-reject dead silence or pure sub-100Hz mains hum; let Whisper decide on soft/warm human voices
        if metrics.active_speech_ms < 80.0 or metrics.rms < 0.0018 or metrics.peak < 0.004:
            return {
                "ok": False,
                "unclear": True,
                "transcript": "",
                "confidence": 0.0,
                "language": language or "auto",
                "reason": "No speech detected — please try again.",
                "metrics": metrics.__dict__,
            }

        if metrics.estimated_snr < 1.25:
            return {
                "ok": False,
                "unclear": True,
                "transcript": "",
                "confidence": 0.0,
                "language": language or "auto",
                "reason": "Background noise too loud relative to speech — please repeat clearly.",
                "metrics": metrics.__dict__,
            }

        if metrics.speech_band_ratio < 0.08:
            return {
                "ok": False,
                "unclear": True,
                "transcript": "",
                "confidence": 0.0,
                "language": language or "auto",
                "reason": "Non-speech low-frequency hum filtered out — please repeat your command.",
                "metrics": metrics.__dict__,
            }

        model = self._get_model()

        # Normalize soft or normal speech cleanly to ~0.55 peak so Whisper decodes soft laptop speech accurately
        norm_samples = samples
        if metrics.rms >= 0.0018 and 0.004 <= metrics.peak < 0.45:
            gain = min(22.0, 0.55 / max(metrics.peak, 1e-4))
            norm_samples = np.clip(samples * gain, -0.98, 0.98).astype(np.float32)

        lang_arg: Optional[str] = None
        if language and language.lower().startswith("en"):
            lang_arg = "en"

        hotwords = self.vocab.hotwords if self.vocab else None
        t_stt = time.perf_counter()
        segments_iter, info = model.transcribe(
            norm_samples,
            language=lang_arg,
            beam_size=1,
            best_of=1,
            temperature=0.0,
            without_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters={
                "threshold": 0.30,
                "min_speech_duration_ms": 100,
                "min_silence_duration_ms": 220,
                "speech_pad_ms": 140,
            },
            hotwords=hotwords,
        )
        segments = list(segments_iter)
        stt_ms = round((time.perf_counter() - t_stt) * 1000.0, 1)
        if not segments:
            return {
                "ok": False,
                "unclear": True,
                "transcript": "",
                "confidence": 0.0,
                "language": getattr(info, "language", language or "en"),
                "reason": "Unclear speech — please repeat closer to the microphone.",
                "stt_ms": stt_ms,
                "total_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
                "metrics": metrics.__dict__,
            }

        raw_text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        full_text = normalize_spoken_transcript(raw_text, self.vocab)
        total_dur = sum(max(0.05, float(seg.end - seg.start)) for seg in segments)
        avg_logprob = sum(float(seg.avg_logprob) * max(0.05, float(seg.end - seg.start)) for seg in segments) / total_dur
        no_speech_prob = sum(float(seg.no_speech_prob) * max(0.05, float(seg.end - seg.start)) for seg in segments) / total_dur
        max_compression = max(float(getattr(seg, "compression_ratio", 1.0)) for seg in segments)

        ok, confidence, reject_reason = validate_transcript_clarity(
            full_text,
            avg_logprob=avg_logprob,
            no_speech_prob=no_speech_prob,
            compression_ratio=max_compression,
        )

        detected_lang = getattr(info, "language", language or "en")
        total_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
        if not ok:
            return {
                "ok": False,
                "unclear": True,
                "transcript": full_text,
                "raw_transcript": raw_text,
                "confidence": confidence,
                "language": detected_lang,
                "reason": reject_reason or "Unclear speech — please repeat.",
                "stt_ms": stt_ms,
                "total_ms": total_ms,
                "metrics": metrics.__dict__,
            }

        return {
            "ok": True,
            "unclear": False,
            "transcript": full_text,
            "raw_transcript": raw_text,
            "confidence": confidence,
            "language": detected_lang,
            "reason": None,
            "stt_ms": stt_ms,
            "total_ms": total_ms,
            "metrics": metrics.__dict__,
        }


_stt_singleton: Optional[ProcessedAudioSttService] = None


def get_voice_stt_service() -> ProcessedAudioSttService:
    global _stt_singleton
    if _stt_singleton is None:
        _stt_singleton = ProcessedAudioSttService()
    return _stt_singleton
