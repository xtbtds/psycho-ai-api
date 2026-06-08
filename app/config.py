from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    supabase_url: str = Field(alias="SUPABASE_URL")
    supabase_anon_key: str = Field(alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(alias="SUPABASE_SERVICE_ROLE_KEY")

    openai_api_key: str = Field(alias="OPENAI_API_KEY")
    llm_base_url: str = Field(default="https://api.openai.com/v1", alias="LLM_BASE_URL")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")

    monthly_summary_limit: int = Field(default=50, alias="MONTHLY_SUMMARY_LIMIT")
    monthly_token_limit: int = Field(default=300_000, alias="MONTHLY_TOKEN_LIMIT")
    min_session_chars: int = Field(default=300, alias="MIN_SESSION_CHARS")
    max_session_chars: int = Field(default=12_000, alias="MAX_SESSION_CHARS")
    max_previous_context_chars: int = Field(default=6_000, alias="MAX_PREVIOUS_CONTEXT_CHARS")


@lru_cache
def get_settings() -> Settings:
    return Settings()
