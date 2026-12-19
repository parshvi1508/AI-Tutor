"""Fetches voice model files. Run as a script while building the image.

Reads the environment directly and imports nothing from src: at build time
none of the API's required settings exist yet.
"""

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Files published by the kokoro-onnx project itself (see its README).
KOKORO_RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
KOKORO_MODEL_FILE = "kokoro-v1.0.int8.onnx"
KOKORO_VOICES_FILE = "voices-v1.0.bin"


def _download_once(filename: str, cache_dir: Path) -> Path:
    """Fetches a model file unless it is already cached. Written to a .part
    file first so an interrupted download is never mistaken for a model."""
    target = cache_dir / filename
    if target.is_file():
        return target
    import httpx

    cache_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    logger.info("Downloading %s", filename)
    with httpx.stream("GET", f"{KOKORO_RELEASE}/{filename}", follow_redirects=True, timeout=60.0) as response:
        response.raise_for_status()
        with open(partial, "wb") as out:
            for block in response.iter_bytes():
                out.write(block)
    partial.replace(target)
    return target


def kokoro_files(cache_dir: Path) -> tuple[Path, Path]:
    return _download_once(KOKORO_MODEL_FILE, cache_dir), _download_once(KOKORO_VOICES_FILE, cache_dir)


if __name__ == "__main__":
    from faster_whisper import download_model

    logging.basicConfig(level=logging.INFO)
    kokoro_files(Path(os.environ.get("KOKORO_MODEL_DIR", "data/models")))
    download_model(os.environ.get("WHISPER_MODEL", "base"))
