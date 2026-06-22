from pydantic import BaseModel, Field


class GenerateSessionSummaryRequest(BaseModel):
    session_id: str
    force_regenerate: bool = False


class GenerateDynamicsAnalysisRequest(BaseModel):
    client_id: str
    force_regenerate: bool = False


class MainTopic(BaseModel):
    category: str
    text: str


class ImportantMoment(BaseModel):
    title: str
    description: str


class SessionSummaryData(BaseModel):
    main_topics: list[MainTopic] = Field(default_factory=list)
    important_moments: list[ImportantMoment] = Field(default_factory=list)
    risks_and_notes: str = ""
    recommendations: list[str] = Field(default_factory=list)
    next_session_focus: str = ""
    next_session_research_questions: list[str] = Field(default_factory=list)


class GenerateSessionSummaryResponse(BaseModel):
    session_id: str
    client_id: str
    data: SessionSummaryData
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached: bool = False


class DynamicsAnalysisData(BaseModel):
    sessions_count: int = 0
    progress_summary: str = ""
    stable_zones: list[str] = Field(default_factory=list)
    recurring_patterns: dict[str, str] = Field(default_factory=dict)
    risk_zones: str = ""
    hypothesis: str = ""


class GenerateDynamicsAnalysisResponse(BaseModel):
    client_id: str
    data: DynamicsAnalysisData
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached: bool = False


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
