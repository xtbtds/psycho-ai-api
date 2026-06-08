from pydantic import BaseModel, Field


class GenerateSessionSummaryRequest(BaseModel):
    session_id: str
    force_regenerate: bool = False


class GenerateSessionSummaryResponse(BaseModel):
    session_id: str
    client_id: str
    summary: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached: bool = False


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
