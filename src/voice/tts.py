import asyncio
import io
import logging
import re
import struct
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from src.config import settings
from src.models.voice import TTSResult
from src.voice.download_models import kokoro_files
from src.voice.runtime import VoiceWorkerError, voice_runtime

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 5000
SEGMENT_TIMEOUT = 60.0

_LATEX_MARKER = re.compile(r"\[LaTeX:.*?\]", re.DOTALL)


def _strip_latex_for_speech(text: str) -> str:
    """TTS reads an equation description, not raw LaTeX (spec 5.3)."""
    return _LATEX_MARKER.sub("an equation", text)


# Kokoro's memory grows with input length: ~90 characters peaks near 340MB,
# while 900 in one call was measured at 895MB.
MAX_SEGMENT_CHARS = 90
_PAUSES = (re.compile(r"(?<=[.!?])\s+"), re.compile(r"(?<=[,;:])\s+"), re.compile(r"\s+"))


def split_for_speech(text: str, pauses: tuple[re.Pattern[str], ...] = _PAUSES) -> list[str]:
    """Splits at sentence ends, then clause ends, then words, only as deep as
    needed to keep each segment within MAX_SEGMENT_CHARS. Order is preserved."""
    text = text.strip()
    if len(text) <= MAX_SEGMENT_CHARS:
        return [text] if text else []
    if not pauses:
        return [text[i : i + MAX_SEGMENT_CHARS] for i in range(0, len(text), MAX_SEGMENT_CHARS)]
    segments: list[str] = []
    for piece in pauses[0].split(text):
        for part in split_for_speech(piece, pauses[1:]):
            if segments and pauses[0] is not _PAUSES[0] and len(segments[-1]) + len(part) < MAX_SEGMENT_CHARS:
                segments[-1] = f"{segments[-1]} {part}"
            else:
                segments.append(part)
    return segments


_kokoro: Any = None

# Kokoro's own process serializes inference regardless of caller; a
# concurrent batch of remote calls just queues up as memory spikes on its
# side instead. Mirror the local worker's one-at-a-time behavior here too.
_remote_tts_lock = asyncio.Lock()


def _load_kokoro(model_path: str | None, voices_path: str | None) -> None:
    """Runs in the voice worker process, as does _synthesize_in_worker."""
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro

        from src.voice.kokoro_session import BoundedSession

        if not (model_path and voices_path):
            model_path, voices_path = map(str, kokoro_files(Path(settings.KOKORO_MODEL_DIR)))
        _kokoro = Kokoro.from_session(BoundedSession(model_path), voices_path)


def _synthesize_in_worker(model_path: str | None, voices_path: str | None, voice: str, segment: str) -> Any:
    """Returns (float samples, sample rate)."""
    _load_kokoro(model_path, voices_path)
    return _kokoro.create(segment, voice=voice, speed=1.0)


class TextToSpeech:
    def __init__(
        self,
        voice: str = "af_heart",
        model_path: str | None = None,
        voices_path: str | None = None,
    ):
        self._voice = voice
        self._files = (model_path, voices_path)
        self._use_remote = bool(settings.TTS_SERVICE_URL)

    @property
    def available(self) -> bool:
        if self._use_remote:
            return True
        try:
            voice_runtime.call("tts", _load_kokoro, self._files, SEGMENT_TIMEOUT)
            return True
        except VoiceWorkerError:
            logger.exception("Kokoro unavailable")
            return False

    async def synthesize(self, text: str, abandoned: Callable[[], Awaitable[bool]] | None = None) -> TTSResult | None:
        """`abandoned` is asked between segments. Speech is slow and the worker
        is shared, so audio nobody is waiting for must not hold it."""
        text = _strip_latex_for_speech(text)
        if len(text) > MAX_TEXT_LENGTH:
            text = text[:MAX_TEXT_LENGTH] + "..."

        if self._use_remote:
            return await self._synthesize_remote(text)

        parts = []
        try:
            for segment in split_for_speech(text):
                if abandoned and await abandoned():
                    return None
                parts.append(await self._speak(segment))
        except VoiceWorkerError:
            logger.exception("TTS synthesis failed")
            return None
        return _join(parts) if parts else None

    async def _speak(self, segment: str) -> Any:
        from src.api.deps import thread_pool

        args = (*self._files, self._voice, segment)
        return await asyncio.get_running_loop().run_in_executor(
            thread_pool, voice_runtime.call, "tts", _synthesize_in_worker, args, SEGMENT_TIMEOUT
        )

    async def _synthesize_remote(self, text: str) -> TTSResult | None:
        import httpx

        headers: dict[str, str] = {}
        if settings.TTS_SERVICE_API_KEY:
            headers["Authorization"] = f"Bearer {settings.TTS_SERVICE_API_KEY}"

        try:
            async with _remote_tts_lock, httpx.AsyncClient(timeout=SEGMENT_TIMEOUT * 2) as client:
                response = await client.post(
                    f"{settings.TTS_SERVICE_URL.rstrip('/')}/v1/synthesize",
                    json={"text": text, "voice": self._voice, "speed": 1.0},
                    headers=headers,
                )
            if response.status_code != 200:
                logger.error("TTS service returned %d: %s", response.status_code, response.text[:200])
                return None

            duration = float(response.headers.get("X-Duration-Seconds", "0"))
            sample_rate = int(response.headers.get("X-Sample-Rate", "24000"))

            return TTSResult(
                audio_bytes=response.content,
                format="wav",
                duration_seconds=duration,
                sample_rate=sample_rate,
            )
        except Exception:
            logger.exception("Remote TTS call failed")
            return None


def _join(parts: list[Any]) -> TTSResult:
    import numpy as np

    samples, sample_rate = np.concatenate([audio for audio, _ in parts]), parts[0][1]
    return TTSResult(
        audio_bytes=_samples_to_wav(samples, sample_rate),
        format="wav",
        duration_seconds=len(samples) / sample_rate,
        sample_rate=sample_rate,
    )


def _samples_to_wav(samples, sample_rate: int) -> bytes:
    import numpy as np

    if isinstance(samples, np.ndarray):
        pcm = (samples * 32767).astype(np.int16)
    else:
        pcm = samples

    buf = io.BytesIO()
    num_samples = len(pcm)
    data_size = num_samples * 2

    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + data_size))
    buf.write(b"WAVE")
    buf.write(b"fmt ")
    buf.write(struct.pack("<I", 16))
    buf.write(struct.pack("<HHIIHH", 1, 1, sample_rate, sample_rate * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(pcm.tobytes())

    return buf.getvalue()
