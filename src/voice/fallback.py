from collections.abc import Awaitable, Callable

from src.models.voice import VoiceResponse
from src.voice.tts import TextToSpeech


async def voice_response(
    text: str, tts: TextToSpeech, abandoned: Callable[[], Awaitable[bool]] | None = None
) -> VoiceResponse:
    result = await tts.synthesize(text, abandoned)

    if result is not None:
        return VoiceResponse(
            text=text,
            audio=result.audio_bytes,
            audio_format=result.format,
        )

    return VoiceResponse(text=text, audio=None, audio_format=None)
