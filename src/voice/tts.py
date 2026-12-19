import io
import logging
import re
import struct
from typing import Any

from src.models.voice import TTSResult

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 5000
SYNTHESIZE_TIMEOUT = 30

_LATEX_MARKER = re.compile(r"\[LaTeX:.*?\]", re.DOTALL)


def _strip_latex_for_speech(text: str) -> str:
    """TTS reads an equation description, not raw LaTeX (spec 5.3)."""
    return _LATEX_MARKER.sub("an equation", text)


class TextToSpeech:
    def __init__(
        self,
        voice: str = "af_heart",
        model_path: str | None = None,
        voices_path: str | None = None,
    ):
        self._voice = voice
        self._model: Any = None
        self._model_path = model_path
        self._voices_path = voices_path

    def _load_model(self) -> None:
        if self._model is not None:
            return
        try:
            from kokoro_onnx import Kokoro

            logger.info("Loading Kokoro TTS model")
            if self._model_path and self._voices_path:
                self._model = Kokoro(self._model_path, self._voices_path)
            else:
                self._resolve_model_paths()
                self._model = Kokoro(self._model_path, self._voices_path)
        except ImportError:
            logger.warning("kokoro-onnx not installed, TTS unavailable")
            raise
        except Exception:
            logger.exception("Failed to load Kokoro TTS model")
            raise

    def _resolve_model_paths(self) -> None:
        from huggingface_hub import hf_hub_download

        repo = "hexgrad/Kokoro-82M-v1.1-ONNX"
        self._model_path = hf_hub_download(repo, "kokoro-v1.1.onnx")
        self._voices_path = hf_hub_download(repo, "voices-v1.1.bin")

    @property
    def available(self) -> bool:
        try:
            self._load_model()
            return True
        except Exception:
            return False

    def _synthesize_sync(self, text: str) -> TTSResult | None:
        try:
            samples, sample_rate = self._model.create(text, voice=self._voice, speed=1.0)
            wav_bytes = _samples_to_wav(samples, sample_rate)
            duration = len(samples) / sample_rate
            return TTSResult(
                audio_bytes=wav_bytes,
                format="wav",
                duration_seconds=duration,
                sample_rate=sample_rate,
            )
        except Exception:
            logger.exception("TTS synthesis failed")
            return None

    async def synthesize(self, text: str) -> TTSResult | None:
        if not text.strip():
            return None

        try:
            self._load_model()
        except Exception:
            logger.warning("TTS model not available")
            return None

        text = _strip_latex_for_speech(text)

        if len(text) > MAX_TEXT_LENGTH:
            text = text[:MAX_TEXT_LENGTH] + "..."

        import asyncio

        from src.api.deps import thread_pool

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            thread_pool,
            self._synthesize_sync,
            text,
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
