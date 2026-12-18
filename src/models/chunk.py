from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ChunkMetadata(BaseModel):
    source_pages: list[int] = Field(min_length=1)
    source_block_ids: list[UUID] = Field(min_length=1)
    parent_heading: str | None = None


class Chunk(BaseModel):
    chunk_id: UUID = Field(default_factory=uuid4)
    document_id: UUID
    content: str = Field(min_length=1)
    token_count: int = Field(ge=1)
    embedding: list[float] | None = None
    source_pages: list[int] = Field(min_length=1)
    source_block_ids: list[UUID] = Field(min_length=1)
    parent_heading: str | None = None
    chunk_index: int = Field(ge=0)
