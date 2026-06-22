from datetime import date
from typing import Any

import httpx

from .config import Settings


class SupabaseError(RuntimeError):
    pass


class SupabaseClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.rest_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self.auth_url = f"{settings.supabase_url.rstrip('/')}/auth/v1"

    async def get_user(self, jwt: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{self.auth_url}/user",
                headers={
                    "apikey": self.settings.supabase_anon_key,
                    "Authorization": f"Bearer {jwt}",
                },
            )
        if response.status_code != 200:
            raise SupabaseError("Invalid Supabase user token")
        return response.json()

    async def fetch_session_for_user(self, session_id: str, therapist_id: str) -> dict[str, Any] | None:
        select = (
            "id,client_id,session_date,title,status,notes,session_request,"
            "emotional_background,core_need,cognitive_distortions,intervention_techniques,"
            "new_experience,session_progress,overall_progress,next_steps,homework,topics,"
            "session_tags,client_request,defense_mechanisms,body_reactions,countertransference,"
            "clients!inner(full_name,therapy_request,therapy_goal,main_problem,therapist_id,"
            "resources_and_strong_sides)"
        )
        rows = await self._rest_get(
            "/sessions",
            params={
                "id": f"eq.{session_id}",
                "clients.therapist_id": f"eq.{therapist_id}",
                "select": select,
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    async def fetch_previous_sessions(
        self, client_id: str, therapist_id: str, before_session_date: str
    ) -> list[dict[str, Any]]:
        select = (
            "id,session_date,title,notes,session_request,emotional_background,core_need,"
            "cognitive_distortions,intervention_techniques,new_experience,session_progress,"
            "overall_progress,next_steps,homework,topics,session_tags,client_request,"
            "defense_mechanisms,body_reactions,countertransference"
        )
        return await self._rest_get(
            "/sessions",
            params={
                "client_id": f"eq.{client_id}",
                "therapist_id": f"eq.{therapist_id}",
                "status": "eq.completed",
                "session_date": f"lt.{before_session_date}",
                "select": select,
                "order": "session_date.desc",
                "limit": "5",
            },
        )

    async def fetch_all_client_sessions(
        self, client_id: str, therapist_id: str
    ) -> list[dict[str, Any]]:
        select = (
            "id,session_date,title,notes,session_request,emotional_background,core_need,"
            "cognitive_distortions,intervention_techniques,new_experience,session_progress,"
            "overall_progress,next_steps,homework,topics,client_request,"
            "defense_mechanisms,body_reactions,countertransference"
        )
        return await self._rest_get(
            "/sessions",
            params={
                "client_id": f"eq.{client_id}",
                "therapist_id": f"eq.{therapist_id}",
                "status": "eq.completed",
                "select": select,
                "order": "session_date.asc",
                "limit": "50",
            },
        )

    async def fetch_client_for_therapist(
        self, client_id: str, therapist_id: str
    ) -> dict[str, Any] | None:
        rows = await self._rest_get(
            "/clients",
            params={
                "id": f"eq.{client_id}",
                "therapist_id": f"eq.{therapist_id}",
                "select": "id,full_name,main_problem,therapy_request,therapy_goal,resources_and_strong_sides",
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    async def fetch_session_summary(self, session_id: str) -> dict[str, Any] | None:
        rows = await self._rest_get(
            "/ai_session_summary",
            params={
                "session_id": f"eq.{session_id}",
                "select": "main_topics,important_moments,risks_and_notes,recommendations,"
                          "next_session_focus,next_session_research_questions",
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    async def upsert_session_summary(self, session_id: str, data: dict[str, Any]) -> None:
        await self._rest_upsert(
            "/ai_session_summary",
            json={"session_id": session_id, **data},
        )

    async def fetch_dynamics_analysis(self, client_id: str) -> dict[str, Any] | None:
        rows = await self._rest_get(
            "/ai_dynamics_analysis",
            params={
                "client_id": f"eq.{client_id}",
                "select": "sessions_count,progress_summary,stable_zones,recurring_patterns,"
                          "risk_zones,hypothesis",
                "limit": "1",
            },
        )
        return rows[0] if rows else None

    async def upsert_dynamics_analysis(self, client_id: str, data: dict[str, Any]) -> None:
        await self._rest_upsert(
            "/ai_dynamics_analysis",
            json={"client_id": client_id, **data},
        )

    async def reserve_quota(
        self,
        therapist_id: str,
        month_start: date,
        max_summaries: int,
        max_tokens: int,
    ) -> dict[str, Any]:
        return await self._rpc(
            "consume_ai_summary_quota",
            {
                "p_therapist_id": therapist_id,
                "p_month_start": month_start.isoformat(),
                "p_max_summaries": max_summaries,
                "p_max_tokens": max_tokens,
            },
        )

    async def refund_quota(self, therapist_id: str, month_start: date) -> None:
        await self._rpc(
            "refund_ai_summary_quota",
            {
                "p_therapist_id": therapist_id,
                "p_month_start": month_start.isoformat(),
            },
        )

    async def add_token_usage(self, therapist_id: str, month_start: date, tokens: int) -> None:
        await self._rpc(
            "add_ai_token_usage",
            {
                "p_therapist_id": therapist_id,
                "p_month_start": month_start.isoformat(),
                "p_tokens": tokens,
            },
        )

    async def log_event(self, payload: dict[str, Any]) -> None:
        await self._rest_post("/ai_events", json=payload)

    async def _rest_get(self, path: str, params: dict[str, str]) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.rest_url}{path}",
                params=params,
                headers=self._service_headers(),
            )
        return self._handle(response)

    async def _rest_post(self, path: str, json: dict[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.rest_url}{path}",
                json=json,
                headers=self._service_headers(),
            )
        return self._handle(response)

    async def _rest_upsert(self, path: str, json: dict[str, Any]) -> Any:
        headers = {
            **self._service_headers(),
            "Prefer": "resolution=merge-duplicates,return=representation",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.rest_url}{path}",
                json=json,
                headers=headers,
            )
        return self._handle(response)

    async def _rest_patch(self, path: str, params: dict[str, str], json: dict[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.patch(
                f"{self.rest_url}{path}",
                params=params,
                json=json,
                headers=self._service_headers(),
            )
        return self._handle(response)

    async def _rpc(self, function_name: str, payload: dict[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.rest_url}/rpc/{function_name}",
                json=payload,
                headers=self._service_headers(),
            )
        return self._handle(response)

    def _service_headers(self) -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_service_role_key,
            "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Prefer": "return=representation",
        }

    @staticmethod
    def _handle(response: httpx.Response) -> Any:
        if response.status_code >= 400:
            raise SupabaseError(f"Supabase error {response.status_code}: {response.text}")
        if not response.content:
            return None
        return response.json()
