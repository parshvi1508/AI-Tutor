import logging
from pathlib import Path
from typing import Any

from src.config import settings
from src.models.voice import Segment, STTResult

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".wav", ".webm", ".mp3", ".m4a"}
MAX_AUDIO_SIZE = 25 * 1024 * 1024
MAX_DURATION_SECONDS = 120
TRANSCRIBE_TIMEOUT = 60


class SpeechToText:
    def __init__(self, model_size: str | None = None):
        self._model_size = model_size or settings.WHISPER_MODEL
        self._model: Any = None

    def _load_model(self) -> None:
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel

            logger.info("Loading Whisper model: %s", self._model_size)
            self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
        except ImportError:
            logger.warning("faster-whisper not installed, STT unavailable")
            raise
        except Exception:
            logger.exception("Failed to load Whisper model")
            raise

    @property
    def available(self) -> bool:
        try:
            self._load_model()
            return True
        except Exception:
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

    def _transcribe_sync(self, audio_path: Path) -> tuple:
        segments_raw, info = self._model.transcribe(
            str(audio_path),
            beam_size=5,
            vad_filter=True,
        )
        # faster-whisper returns segments as a lazy generator: each next()
        # call does that chunk's actual beam-search decode. list() here,
        # still inside the thread-pool call, is what actually moves that
        # decode work off the event loop -- iterating the generator back in
        # the async method (as this used to do) would block the loop on
        # every segment despite the model call itself being offloaded.
        return list(segments_raw), info

    async def transcribe(self, audio_path: Path) -> STTResult:
        self._validate_audio(audio_path)
        self._load_model()

        import asyncio

        from src.api.deps import thread_pool

        loop = asyncio.get_running_loop()
        segments_raw, info = await loop.run_in_executor(
            thread_pool,
            self._transcribe_sync,
            audio_path,
        )

        # The 25MB size cap doesn't bound duration: a low-bitrate mono WAV
        # can pack well over MAX_DURATION_SECONDS into that size. Can't know
        # true duration before decoding without a new dependency, so this
        # checks the decoded duration faster-whisper already reports.
        duration = info.duration or 0.0
        if duration > MAX_DURATION_SECONDS:
            raise ValueError(f"Audio duration ({duration:.0f}s) exceeds the {MAX_DURATION_SECONDS}s limit")

        segments: list[Segment] = []
        text_parts: list[str] = []

        for seg in segments_raw:
            text_parts.append(seg.text.strip())
            segments.append(Segment(start=seg.start, end=seg.end, text=seg.text.strip()))

        full_text = " ".join(text_parts)
        confidence = 0.0
        if segments:
            confidence = (
                min(1.0, max(0.0, 1.0 - (info.log_prob / -10.0)))
                if hasattr(info, "log_prob") and info.log_prob
                else 0.5
            )

        return STTResult(
            text=full_text,
            language=info.language or "unknown",
            confidence=confidence,
            duration_seconds=info.duration or 0.0,
            segments=segments,
        )
