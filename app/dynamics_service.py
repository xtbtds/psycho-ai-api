from datetime import UTC, datetime
from typing import Any

from .config import Settings
from .summary_service import SummaryError, call_llm_json, compact_text, format_session
from .supabase_client import SupabaseClient


def build_dynamics_prompt(
    client: dict[str, Any],
    sessions: list[dict[str, Any]],
    settings: Settings,
) -> str:
    client_context = "\n".join(
        line
        for line in [
            f"Клиент: {client.get('full_name')}",
            f"Основная проблема: {client.get('main_problem')}" if client.get("main_problem") else "",
            f"Запрос на терапию: {client.get('therapy_request')}" if client.get("therapy_request") else "",
            f"Цель терапии: {client.get('therapy_goal')}" if client.get("therapy_goal") else "",
            f"Ресурсы и сильные стороны: {client.get('resources_and_strong_sides')}"
            if client.get("resources_and_strong_sides")
            else "",
        ]
        if line
    )

    sessions_parts: list[str] = []
    for i, session in enumerate(sessions, 1):
        session_text = format_session(session, 1500)
        sessions_parts.append(f"Сессия {i} ({session.get('session_date', '')}):\n{session_text}")

    sessions_context = compact_text(
        "\n\n---\n\n".join(sessions_parts),
        settings.max_previous_context_chars * 2,
    )

    return f"""Ты помогаешь психотерапевту увидеть динамику клиента за весь период работы.

Задача: проанализировать все сессии клиента и вернуть структурированный JSON-анализ динамики.

Правила:
- Ответ строго на русском языке.
- Верни ТОЛЬКО валидный JSON, без объяснений вокруг.
- Не ставь диагнозы и не выдумывай факты — только то, что есть в данных.
- Паттерны в recurring_patterns должны быть конкретными и уникальными для этого клиента,
  не используй шаблонные названия — выведи их из реального поведения в сессиях.

Данные клиента:
{client_context}

Всего сессий для анализа: {len(sessions)}

Сессии (от ранних к поздним):
{sessions_context}

Верни JSON строго в следующем формате:
{{
  "dynamics_summary": "2-3 предложения об общем прогрессе клиента за весь период работы",
  "stable_zones": [
    "Описание ресурса или стабильной зоны жизни клиента",
    ...
  ],
  "recurring_patterns": {{
    "Название паттерна у этого клиента": "Описание как и когда он проявляется в сессиях",
    ...
  }},
  "risk_zones": "Описание зон риска и потенциально сложных тем. Пустая строка если рисков нет.",
  "hypothesis": "Глубинная гипотеза о психологических механизмах или связях для дальнейшего исследования"
}}

stable_zones: 1-4 элемента. Ключей в recurring_patterns: 2-5."""


async def generate_dynamics_analysis(
    *,
    client_id: str,
    therapist_id: str,
    force_regenerate: bool,
    settings: Settings,
    supabase: SupabaseClient,
) -> dict[str, Any]:
    client = await supabase.fetch_client_for_therapist(client_id, therapist_id)
    if not client:
        raise SummaryError("Client not found or access denied")

    existing = await supabase.fetch_dynamics_analysis(client_id)
    if existing and not force_regenerate:
        return {
            "client_id": client_id,
            "data": existing,
            "model": settings.llm_model,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cached": True,
        }

    sessions = await supabase.fetch_all_client_sessions(client_id, therapist_id)
    if not sessions:
        raise SummaryError("No completed sessions found for this client")

    month_start = datetime.now(UTC).date().replace(day=1)
    db_limits = await supabase.fetch_monthly_limits(therapist_id, month_start)
    max_summaries = db_limits["monthly_request_limit"] if db_limits["monthly_request_limit"] is not None else settings.monthly_summary_limit
    max_tokens = db_limits["monthly_token_limit"] if db_limits["monthly_token_limit"] is not None else settings.monthly_token_limit
    quota = await supabase.reserve_quota(
        therapist_id=therapist_id,
        month_start=month_start,
        max_summaries=max_summaries,
        max_tokens=max_tokens,
    )
    if not quota.get("allowed"):
        raise SummaryError(quota.get("reason", "AI quota exceeded"))

    try:
        prompt = build_dynamics_prompt(client, sessions, settings)
        result_json, usage = await call_llm_json(prompt, settings, max_tokens=900)

        analysis_data = {
            "sessions_count": len(sessions),
            "dynamics_summary": result_json.get("dynamics_summary") or "",
            "stable_zones": result_json.get("stable_zones") or [],
            "recurring_patterns": result_json.get("recurring_patterns") or {},
            "risk_zones": result_json.get("risk_zones") or "",
            "hypothesis": result_json.get("hypothesis") or "",
        }

        await supabase.upsert_dynamics_analysis(client_id, analysis_data)
        await supabase.add_token_usage(therapist_id, month_start, usage["total_tokens"])
        await supabase.log_event({
            "therapist_id": therapist_id,
            "client_id": client_id,
            "status": "done",
            "type": "CLIENT_DYNAMICS_ANALYSIS",
            "model": settings.llm_model,
            "input_tokens": usage["input_tokens"],
            "output_tokens": usage["output_tokens"],
            "total_tokens": usage["total_tokens"],
        })
    except Exception as exc:
        await supabase.refund_quota(therapist_id, month_start)
        await supabase.log_event({
            "therapist_id": therapist_id,
            "client_id": client_id,
            "status": "failed",
            "type": "CLIENT_DYNAMICS_ANALYSIS",
            "model": settings.llm_model,
            "error_message": str(exc)[:1000],
        })
        raise

    return {
        "client_id": client_id,
        "data": analysis_data,
        "model": settings.llm_model,
        **usage,
        "cached": False,
    }
