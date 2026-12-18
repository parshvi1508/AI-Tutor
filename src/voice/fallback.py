from src.models.voice import VoiceResponse
from src.voice.tts import TextToSpeech


async def voice_response(text: str, tts: TextToSpeech) -> VoiceResponse:
    result = await tts.synthesize(text)

    if result is not None:
        return VoiceResponse(
            text=text,
            audio=result.audio_bytes,
            audio_format=result.format,
        )

    return VoiceResponse(text=text, audio=None, audio_format=None)
