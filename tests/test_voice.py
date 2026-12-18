import numpy as np
import pytest

from src.models.voice import VoiceResponse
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


class TestTTSFallback:
    def test_unavailable_returns_none(self):
        tts = TextToSpeech()
        assert not tts.available

    @pytest.mark.asyncio
    async def test_synthesize_returns_none_when_unavailable(self):
        tts = TextToSpeech()
        result = await tts.synthesize("Hello")
        assert result is None

    @pytest.mark.asyncio
    async def test_fallback_always_returns_text(self):
        from src.voice.fallback import voice_response

        tts = TextToSpeech()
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
        stt._model = None

        with pytest.raises(FileNotFoundError):
            stt._validate_audio(Path("nonexistent.wav"))

    def test_bad_extension(self):
        import tempfile
        from pathlib import Path

        from src.voice.stt import SpeechToText

        stt = SpeechToText.__new__(SpeechToText)
        stt._model_size = "base"
        stt._model = None

        with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as f:
            f.write(b"fake")
            tmp = Path(f.name)

        try:
            with pytest.raises(ValueError, match="Unsupported format"):
                stt._validate_audio(tmp)
        finally:
            tmp.unlink(missing_ok=True)
