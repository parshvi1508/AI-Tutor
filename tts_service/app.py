"""Standalone Kokoro TTS microservice.

Runs Kokoro ONNX in its own deployable process, so TTS synthesis can't
compete for memory with OCR, embedding, or the main API. The main app
calls POST /v1/synthesize instead of running voice.tts locally whenever
TTS_SERVICE_URL is set; with it unset, the main app runs Kokoro
in-process exactly as before this split.
"""

import io
import logging
import os
import struct
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

TTS_SERVICE_API_KEY = os.environ.get("TTS_SERVICE_API_KEY", "")
KOKORO_MODEL_DIR = os.environ.get("KOKORO_MODEL_DIR", "data/models")
MAX_TEXT_LENGTH = 5000

app = FastAPI(title="ai-tutor-tts-service")

_kokoro = None
_voices_path: str | None = None


def _load_kokoro() -> None:
    global _kokoro, _voices_path
    if _kokoro is not None:
        return

    from kokoro_onnx import Kokoro

    cache_dir = Path(KOKORO_MODEL_DIR)
    model_file = cache_dir / "kokoro-v1.0.int8.onnx"
    voices_file = cache_dir / "voices-v1.0.bin"

    if not model_file.is_file() or not voices_file.is_file():
        from src.voice.download_models import kokoro_files
        kokoro_files(cache_dir)

    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    provider = ("CPUExecutionProvider", {"arena_extend_strategy": "kSameAsRequested"})
    session = ort.InferenceSession(str(model_file), options, providers=[provider])

    class _BoundedSession:
        def __init__(self, sess: ort.InferenceSession) -> None:
            self._session = sess
            self._run_options = ort.RunOptions()
            self._run_options.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")

        def run(self, output_names, inputs: dict):
            return self._session.run(output_names, inputs, self._run_options)

        def __getattr__(self, name: str):
            return getattr(self._session, name)

    _kokoro = Kokoro.from_session(_BoundedSession(session), str(voices_file))
    _voices_path = str(voices_file)
    logger.info("Kokoro TTS model loaded from %s", cache_dir)


def _check_auth(authorization: str | None) -> None:
    if not TTS_SERVICE_API_KEY:
        return
    expected = f"Bearer {TTS_SERVICE_API_KEY}"
    import secrets as _secrets
    if not _secrets.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Valid authentication required")


class SynthesizeRequest(BaseModel):
    text: str = Field(..., max_length=MAX_TEXT_LENGTH)
    voice: str = Field(default="af_heart")
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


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


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "model": "kokoro-v1.0.int8.onnx"}


@app.post("/v1/synthesize")
async def synthesize(
    body: SynthesizeRequest,
    authorization: str | None = Header(None),
) -> Response:
    _check_auth(authorization)

    import asyncio
    import re

    _load_kokoro()

    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text must not be empty")

    _LATEX_MARKER = re.compile(r"\[LaTeX:.*?\]", re.DOTALL)
    text = _LATEX_MARKER.sub("an equation", text)

    MAX_SEGMENT_CHARS = 90
    _PAUSES = (re.compile(r"(?<=[.!?])\s+"), re.compile(r"(?<=[,;:])\s+"), re.compile(r"\s+"))

    def split_for_speech(text: str, pauses=_PAUSES) -> list[str]:
        text = text.strip()
        if len(text) <= MAX_SEGMENT_CHARS:
            return [text] if text else []
        if not pauses:
            return [text[i:i + MAX_SEGMENT_CHARS] for i in range(0, len(text), MAX_SEGMENT_CHARS)]
        segments: list[str] = []
        for piece in pauses[0].split(text):
            for part in split_for_speech(piece, pauses[1:]):
                if segments and pauses[0] is not _PAUSES[0] and len(segments[-1]) + len(part) < MAX_SEGMENT_CHARS:
                    segments[-1] = f"{segments[-1]} {part}"
                else:
                    segments.append(part)
        return segments

    segments = split_for_speech(text)
    if not segments:
        raise HTTPException(status_code=400, detail="No speakable text after processing")

    import numpy as np

    loop = asyncio.get_running_loop()
    parts = []
    for segment in segments:
        samples, sr = await loop.run_in_executor(
            None, lambda s=segment: _kokoro.create(s, voice=body.voice, speed=body.speed)
        )
        parts.append((samples, sr))

    all_samples = np.concatenate([s for s, _ in parts])
    sample_rate = parts[0][1]
    wav_bytes = _samples_to_wav(all_samples, sample_rate)

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={
            "X-Duration-Seconds": str(len(all_samples) / sample_rate),
            "X-Sample-Rate": str(sample_rate),
        },
    )
