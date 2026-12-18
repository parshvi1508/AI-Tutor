from pydantic import BaseModel, Field


class Segment(BaseModel):
    start: float
    end: float
    text: str


class STTResult(BaseModel):
    text: str
    language: str
    confidence: float = Field(ge=0.0, le=1.0)
    duration_seconds: float = Field(ge=0.0)
    segments: list[Segment] = Field(default_factory=list)


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class TTSResult(BaseModel):
    audio_bytes: bytes
    format: str = "wav"
    duration_seconds: float = Field(ge=0.0)
    sample_rate: int = Field(gt=0)


class VoiceResponse(BaseModel):
    text: str
    audio: bytes | None = None
    audio_format: str | None = None
