from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings
from .dynamics_service import generate_dynamics_analysis
from .models import (
    GenerateDynamicsAnalysisRequest,
    GenerateDynamicsAnalysisResponse,
    GenerateSessionSummaryRequest,
    GenerateSessionSummaryResponse,
    HealthResponse,
)
from .summary_service import SummaryError, generate_session_summary
from .supabase_client import SupabaseClient, SupabaseError

app = FastAPI(title="Psycho AI Backend", version="0.2.0")
bearer_scheme = HTTPBearer(auto_error=False)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_bearer_token(credentials: HTTPAuthorizationCredentials | None) -> str:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    return credentials.credentials


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@app.post("/ai/session-summary", response_model=GenerateSessionSummaryResponse)
async def create_session_summary(
    payload: GenerateSessionSummaryRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> GenerateSessionSummaryResponse:
    token = extract_bearer_token(credentials)
    supabase = await SupabaseClient.create(settings)
    try:
        user = await supabase.get_user(token)
        result = await generate_session_summary(
            session_id=payload.session_id,
            therapist_id=user["id"],
            force_regenerate=payload.force_regenerate,
            settings=settings,
            supabase=supabase,
        )
    except SummaryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SupabaseError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return GenerateSessionSummaryResponse(**result)


@app.post("/ai/dynamics-analysis", response_model=GenerateDynamicsAnalysisResponse)
async def create_dynamics_analysis(
    payload: GenerateDynamicsAnalysisRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> GenerateDynamicsAnalysisResponse:
    token = extract_bearer_token(credentials)
    supabase = await SupabaseClient.create(settings)
    try:
        user = await supabase.get_user(token)
        result = await generate_dynamics_analysis(
            client_id=payload.client_id,
            therapist_id=user["id"],
            force_regenerate=payload.force_regenerate,
            settings=settings,
            supabase=supabase,
        )
    except SummaryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SupabaseError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return GenerateDynamicsAnalysisResponse(**result)
