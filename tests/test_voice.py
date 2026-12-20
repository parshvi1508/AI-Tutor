import os
import time

import numpy as np
import pytest

from src.models.voice import VoiceResponse
from src.voice.runtime import VoiceRuntime, VoiceWorkerError
from src.voice.tts import TextToSpeech, _samples_to_wav


class TestWavGeneration:
    def test_valid_wav_header(self):
        samples = np.zeros(1000, dtype=np.float32)
        wav = _samples_to_wav(samples, 24000)
        assert wav[:4] == b"RIFF"
        assert wav[8:12] == b"WAVE"
        assert len(wav) == 44 + 1000 * 2

    def test_nonzero_samples(self):
        samples = np.sin(np.linspace(0, 2 * np.pi, 1000)).astype(np.float32)
        wav = _samples_to_wav(samples, 24000)
        data_section = wav[44:]
        assert any(b != 0 for b in data_section)


def _unavailable_tts() -> TextToSpeech:
    return TextToSpeech(model_path="missing.onnx", voices_path="missing.bin")


class TestTTSFallback:
    def test_unavailable_returns_none(self):
        assert not _unavailable_tts().available

    @pytest.mark.asyncio
    async def test_synthesize_returns_none_when_unavailable(self):
        tts = _unavailable_tts()
        result = await tts.synthesize("Hello")
        assert result is None

    @pytest.mark.asyncio
    async def test_abandoned_request_never_reaches_the_worker(self, monkeypatch):
        from src.voice.tts import TextToSpeech

        async def abandoned():
            return True

        def fail(*_):
            raise AssertionError("worker was used")

        monkeypatch.setattr("src.voice.tts.voice_runtime.call", fail)
        assert await TextToSpeech().synthesize("Nobody is listening.", abandoned) is None

    @pytest.mark.asyncio
    async def test_fallback_always_returns_text(self):
        from src.voice.fallback import voice_response

        tts = _unavailable_tts()
        vr = await voice_response("Hello world", tts)
        assert isinstance(vr, VoiceResponse)
        assert vr.text == "Hello world"
        assert vr.audio is None


class TestSTTValidation:
    def test_unsupported_extension(self):
        from pathlib import Path

        from src.voice.stt import SpeechToText

        stt = SpeechToText.__new__(SpeechToText)
        stt._model_size = "base"

        with pytest.raises(FileNotFoundError):
            stt._validate_audio(Path("nonexistent.wav"))

    def test_bad_extension(self):
        import tempfile
        from pathlib import Path

        from src.voice.stt import SpeechToText

        stt = SpeechToText.__new__(SpeechToText)
        stt._model_size = "base"

        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
            f.write(b"fake")
            tmp = Path(f.name)

        try:
            with pytest.raises(ValueError, match="Unsupported format"):
                stt._validate_audio(tmp)
        finally:
            tmp.unlink(missing_ok=True)


class TestVoiceRuntime:
    def test_one_process_per_model_and_none_left_after_idle(self):
        runtime = VoiceRuntime()
        first = runtime.call("stt", os.getpid, (), 60)
        assert runtime.call("stt", os.getpid, (), 60) == first
        assert runtime.call("tts", os.getpid, (), 60) not in (first, os.getpid())
        runtime.stop_if_idle()
        assert runtime._process is None

    def test_crash_and_timeout_are_reported_then_recovered_from(self):
        runtime = VoiceRuntime()
        with pytest.raises(VoiceWorkerError):
            runtime.call("stt", os._exit, (1,), 60)
        with pytest.raises(VoiceWorkerError, match="no result within"):
            runtime.call("stt", time.sleep, (30,), 1)
        assert runtime.call("stt", abs, (-2,), 60) == 2
        runtime.stop_if_idle()


class TestSplitForSpeech:
    def test_keeps_every_word_in_order_within_the_limit(self):
        from src.voice.tts import MAX_SEGMENT_CHARS, split_for_speech

        text = "Short one. " + "Plants store energy, and " * 12 + "then stop. " + "word " * 60 + "End! " + "x" * 200
        segments = split_for_speech(text)

        assert all(0 < len(s) <= MAX_SEGMENT_CHARS for s in segments)
        assert "".join(segments).replace(" ", "") == text.replace(" ", "")
        assert segments[0] == "Short one."

    def test_blank_text_has_no_segments(self):
        from src.voice.tts import split_for_speech

        assert split_for_speech("  ") == []
