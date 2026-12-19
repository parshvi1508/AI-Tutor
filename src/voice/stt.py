import logging
from pathlib import Path
from typing import Any

from src.config import settings
from src.models.voice import Segment, STTResult
from src.voice.runtime import VoiceWorkerError, voice_runtime

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".wav", ".webm", ".mp3", ".m4a"}
MAX_AUDIO_SIZE = 25 * 1024 * 1024
MAX_DURATION_SECONDS = 120
TRANSCRIBE_TIMEOUT = 180.0


_whisper: Any = None


def _load_whisper(model_size: str) -> None:
    """Runs in the voice worker process, as does _transcribe_in_worker."""
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel

        _whisper = WhisperModel(model_size, device="cpu", compute_type="int8")


def _transcribe_in_worker(model_size: str, audio_path: str) -> STTResult:
    _load_whisper(model_size)
    segments_raw, info = _whisper.transcribe(audio_path, beam_size=5, vad_filter=True)
    segments = [Segment(start=s.start, end=s.end, text=s.text.strip()) for s in segments_raw]
    return STTResult(
        text=" ".join(s.text for s in segments),
        language=info.language or "unknown",
        confidence=_confidence(info) if segments else 0.0,
        duration_seconds=info.duration or 0.0,
        segments=segments,
    )


def _confidence(info: Any) -> float:
    if hasattr(info, "log_prob") and info.log_prob:
        return float(min(1.0, max(0.0, 1.0 - (info.log_prob / -10.0))))
    return 0.5


class SpeechToText:
    def __init__(self, model_size: str | None = None):
        self._model_size = model_size or settings.WHISPER_MODEL

    @property
    def available(self) -> bool:
        try:
            voice_runtime.call("stt", _load_whisper, (self._model_size,), TRANSCRIBE_TIMEOUT)
            return True
        except VoiceWorkerError:
            logger.exception("Whisper unavailable")
            return False

    def _validate_audio(self, audio_path: Path) -> None:
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        suffix = audio_path.suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported format: {suffix}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}")

        file_size = audio_path.stat().st_size
        if file_size > MAX_AUDIO_SIZE:
            raise ValueError(f"Audio file exceeds 25MB limit ({file_size / 1024 / 1024:.1f}MB)")

    async def transcribe(self, audio_path: Path) -> STTResult:
        self._validate_audio(audio_path)

        import asyncio

        from src.api.deps import thread_pool

        args = (self._model_size, str(audio_path))
        result = await asyncio.get_running_loop().run_in_executor(
            thread_pool, voice_runtime.call, "stt", _transcribe_in_worker, args, TRANSCRIBE_TIMEOUT
        )

        # The 25MB size cap doesn't bound duration: a low-bitrate mono WAV
        # can pack well over MAX_DURATION_SECONDS into that size. Can't know
        # true duration before decoding without a new dependency, so this
        # checks the decoded duration faster-whisper already reports.
        if result.duration_seconds > MAX_DURATION_SECONDS:
            raise ValueError(
                f"Audio duration ({result.duration_seconds:.0f}s) exceeds the {MAX_DURATION_SECONDS}s limit"
            )
        return result
