from datetime import date
from typing import Any

from postgrest.exceptions import APIError
from supabase import AsyncClient, acreate_client

from .config import Settings


class SupabaseError(RuntimeError):
    pass


class SupabaseClient:
    def __init__(self, client: AsyncClient, settings: Settings):
        self._db = client
        self.settings = settings

    @classmethod
    async def create(cls, settings: Settings) -> "SupabaseClient":
        client = await acreate_client(settings.supabase_url, settings.supabase_service_role_key)
        return cls(client, settings)

    async def get_user(self, jwt: str) -> dict[str, Any]:
        try:
            res = await self._db.auth.get_user(jwt)
        except Exception as exc:
            raise SupabaseError("Invalid Supabase user token") from exc
        if not res or not res.user:
            raise SupabaseError("Invalid Supabase user token")
        return {"id": str(res.user.id), "email": res.user.email}

    async def fetch_session_for_user(self, session_id: str, therapist_id: str) -> dict[str, Any] | None:
        try:
            res = await (
                self._db.table("sessions")
                .select(
                    "id,client_id,session_date,title,status,notes,session_request,"
                    "emotional_background,core_need,cognitive_distortions,intervention_techniques,"
                    "new_experience,session_progress,overall_progress,next_steps,homework,topics,"
                    "session_tags,client_request,defense_mechanisms,body_reactions,countertransference,"
                    "clients!inner(full_name,therapy_request,therapy_goal,main_problem,therapist_id,"
                    "resources_and_strong_sides)"
                )
                .eq("id", session_id)
                .eq("clients.therapist_id", therapist_id)
                .limit(1)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data[0] if res.data else None

    async def fetch_previous_sessions(
        self, client_id: str, therapist_id: str, before_session_date: str
    ) -> list[dict[str, Any]]:
        try:
            res = await (
                self._db.table("sessions")
                .select(
                    "id,session_date,title,notes,session_request,emotional_background,core_need,"
                    "cognitive_distortions,intervention_techniques,new_experience,session_progress,"
                    "overall_progress,next_steps,homework,topics,session_tags,client_request,"
                    "defense_mechanisms,body_reactions,countertransference"
                )
                .eq("client_id", client_id)
                .eq("therapist_id", therapist_id)
                .eq("status", "completed")
                .lt("session_date", before_session_date)
                .order("session_date", desc=True)
                .limit(5)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data

    async def fetch_all_client_sessions(
        self, client_id: str, therapist_id: str
    ) -> list[dict[str, Any]]:
        try:
            res = await (
                self._db.table("sessions")
                .select(
                    "id,session_date,title,notes,session_request,emotional_background,core_need,"
                    "cognitive_distortions,intervention_techniques,new_experience,session_progress,"
                    "overall_progress,next_steps,homework,topics,client_request,"
                    "defense_mechanisms,body_reactions,countertransference"
                )
                .eq("client_id", client_id)
                .eq("therapist_id", therapist_id)
                .eq("status", "completed")
                .order("session_date", desc=False)
                .limit(50)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data

    async def fetch_client_for_therapist(
        self, client_id: str, therapist_id: str
    ) -> dict[str, Any] | None:
        try:
            res = await (
                self._db.table("clients")
                .select("id,full_name,main_problem,therapy_request,therapy_goal,resources_and_strong_sides")
                .eq("id", client_id)
                .eq("therapist_id", therapist_id)
                .limit(1)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data[0] if res.data else None

    async def fetch_session_summary(self, session_id: str) -> dict[str, Any] | None:
        try:
            res = await (
                self._db.table("ai_session_summary")
                .select(
                    "main_topics,important_moments,risks_and_notes,recommendations,"
                    "next_session_focus,next_session_research_questions"
                )
                .eq("session_id", session_id)
                .limit(1)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data[0] if res.data else None

    async def upsert_session_summary(self, session_id: str, data: dict[str, Any]) -> None:
        try:
            await (
                self._db.table("ai_session_summary")
                .upsert({"session_id": session_id, **data})
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc

    async def fetch_dynamics_analysis(self, client_id: str) -> dict[str, Any] | None:
        try:
            res = await (
                self._db.table("ai_dynamics_analysis")
                .select(
                    "sessions_count,dynamics_summary,stable_zones,recurring_patterns,"
                    "risk_zones,hypothesis"
                )
                .eq("client_id", client_id)
                .limit(1)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data[0] if res.data else None

    async def upsert_dynamics_analysis(self, client_id: str, data: dict[str, Any]) -> None:
        try:
            await (
                self._db.table("ai_dynamics_analysis")
                .upsert({"client_id": client_id, **data})
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc

    async def fetch_monthly_limits(
        self, therapist_id: str, month_start: date
    ) -> dict[str, int | None]:
        try:
            res = await (
                self._db.table("ai_usage_monthly")
                .select("monthly_request_limit,monthly_token_limit")
                .eq("therapist_id", therapist_id)
                .eq("month_start", month_start.isoformat())
                .limit(1)
                .execute()
            )
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        if res.data:
            return {
                "monthly_request_limit": res.data[0].get("monthly_request_limit"),
                "monthly_token_limit": res.data[0].get("monthly_token_limit"),
            }
        return {"monthly_request_limit": None, "monthly_token_limit": None}

    async def reserve_quota(
        self,
        therapist_id: str,
        month_start: date,
        max_summaries: int,
        max_tokens: int,
    ) -> dict[str, Any]:
        try:
            res = await self._db.rpc(
                "consume_ai_summary_quota",
                {
                    "p_therapist_id": therapist_id,
                    "p_month_start": month_start.isoformat(),
                    "p_max_summaries": max_summaries,
                    "p_max_tokens": max_tokens,
                },
            ).execute()
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
        return res.data

    async def refund_quota(self, therapist_id: str, month_start: date) -> None:
        try:
            await self._db.rpc(
                "refund_ai_summary_quota",
                {
                    "p_therapist_id": therapist_id,
                    "p_month_start": month_start.isoformat(),
                },
            ).execute()
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc

    async def add_token_usage(self, therapist_id: str, month_start: date, tokens: int) -> None:
        try:
            await self._db.rpc(
                "add_ai_token_usage",
                {
                    "p_therapist_id": therapist_id,
                    "p_month_start": month_start.isoformat(),
                    "p_tokens": tokens,
                },
            ).execute()
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc

    async def log_event(self, payload: dict[str, Any]) -> None:
        try:
            await self._db.table("ai_events").insert(payload).execute()
        except APIError as exc:
            raise SupabaseError(f"Supabase error: {exc}") from exc
