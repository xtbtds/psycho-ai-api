from datetime import UTC, datetime
from typing import Any

import httpx

from .config import Settings
from .supabase_client import SupabaseClient


class SummaryError(RuntimeError):
    pass


def compact_text(value: str | None, max_chars: int) -> str:
    if not value:
        return ""
    text = " ".join(value.split())
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 20].rstrip() + " ...[обрезано]"


def join_list(value: Any) -> str:
    if not value:
        return ""
    if isinstance(value, list):
        return ", ".join(str(item) for item in value if item)
    return str(value)


def format_session(session: dict[str, Any], max_chars: int) -> str:
    fields = [
        ("Дата", session.get("session_date")),
        ("Название", session.get("title")),
        ("Запрос сессии", session.get("session_request")),
        ("Запрос клиента", join_list(session.get("client_request"))),
        ("Темы", join_list(session.get("topics"))),
        ("Заметки", session.get("notes")),
        ("Эмоциональный фон", session.get("emotional_background")),
        ("Ключевая потребность", session.get("core_need")),
        ("Когнитивные искажения", session.get("cognitive_distortions")),
        ("Техники", session.get("intervention_techniques")),
        ("Новый опыт", session.get("new_experience")),
        ("Прогресс сессии", session.get("session_progress")),
        ("Общий прогресс", session.get("overall_progress")),
        ("Следующие шаги", session.get("next_steps")),
        ("Домашнее задание", session.get("homework")),
        ("Защитные механизмы", join_list(session.get("defense_mechanisms"))),
        ("Телесные реакции", join_list(session.get("body_reactions"))),
        ("Контрперенос", join_list(session.get("countertransference"))),
    ]
    lines = [f"{label}: {value}" for label, value in fields if value]
    return compact_text("\n".join(lines), max_chars)


def build_prompt(
    current_session: dict[str, Any],
    previous_sessions: list[dict[str, Any]],
    settings: Settings,
) -> str:
    client = current_session.get("clients") or {}
    previous_context_parts: list[str] = []

    for session in reversed(previous_sessions):
        if session.get("ai_summary"):
            previous_context_parts.append(
                f"Предыдущее AI summary от {session.get('session_date')}:\n{session['ai_summary']}"
            )
        else:
            previous_context_parts.append(format_session(session, 1500))

    previous_context = compact_text(
        "\n\n---\n\n".join(previous_context_parts),
        settings.max_previous_context_chars,
    )

    client_context = "\n".join(
        line
        for line in [
            f"Клиент: {client.get('full_name')}",
            f"Основная проблема: {client.get('main_problem')}" if client.get("main_problem") else "",
            f"Запрос на терапию: {client.get('therapy_request')}" if client.get("therapy_request") else "",
            f"Цель терапии: {client.get('therapy_goal')}" if client.get("therapy_goal") else "",
        ]
        if line
    )

    return f"""Ты помогаешь психотерапевту быстро увидеть динамику клиента.

Задача: сравнить текущую завершенную сессию с предыдущим контекстом и написать очень короткое AI summary прогресса.

Правила:
- Ответ строго на русском языке.
- 1-2 предложения, без списков.
- Не ставь диагнозы и не выдумывай факты.
- Если прогресса не видно, так и скажи мягко и конкретно.
- Фокус: что изменилось, какой сдвиг/регресс/стабилизация заметны, куда стоит обратить внимание дальше.

Данные клиента:
{client_context}

Предыдущий контекст:
{previous_context if previous_context else "Это первая завершенная сессия клиента. Сравнения с прошлой сессией нет."}

Текущая сессия:
{format_session(current_session, settings.max_session_chars)}

Короткое summary:"""


async def call_llm(prompt: str, settings: Settings) -> tuple[str, dict[str, int]]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "messages": [
                    {
                        "role": "system",
                        "content": "Ты аккуратный клинический помощник. Пиши кратко, конкретно и без самоуверенных диагнозов.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 180,
            },
        )

    if response.status_code >= 400:
        raise SummaryError(f"LLM request failed {response.status_code}: {response.text}")

    data = response.json()
    summary = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    usage = data.get("usage") or {}
    if not summary:
        raise SummaryError("LLM returned an empty summary")
    return summary, {
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0),
    }


async def generate_session_summary(
    *,
    session_id: str,
    therapist_id: str,
    force_regenerate: bool,
    settings: Settings,
    supabase: SupabaseClient,
) -> dict[str, Any]:
    current_session = await supabase.fetch_session_for_user(session_id, therapist_id)
    if not current_session:
        raise SummaryError("Session not found or access denied")
    if current_session.get("status") != "completed":
        raise SummaryError("AI summary can be generated only for completed sessions")
    if current_session.get("ai_summary") and not force_regenerate:
        return {
            "session_id": current_session["id"],
            "client_id": current_session["client_id"],
            "summary": current_session["ai_summary"],
            "model": settings.llm_model,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cached": True,
        }

    text_for_min_check = " ".join(
        str(current_session.get(field) or "")
        for field in [
            "notes",
            "session_request",
            "emotional_background",
            "core_need",
            "cognitive_distortions",
            "intervention_techniques",
            "new_experience",
            "next_steps",
            "homework",
        ]
    )
    if len(text_for_min_check.strip()) < settings.min_session_chars:
        raise SummaryError(f"Session text is too short for AI summary, minimum is {settings.min_session_chars} chars")

    month_start = datetime.now(UTC).date().replace(day=1)
    quota = await supabase.reserve_quota(
        therapist_id=therapist_id,
        month_start=month_start,
        max_summaries=settings.monthly_summary_limit,
        max_tokens=settings.monthly_token_limit,
    )
    if not quota.get("allowed"):
        raise SummaryError(quota.get("reason", "AI summary quota exceeded"))

    try:
        previous_sessions = await supabase.fetch_previous_sessions(
            current_session["client_id"],
            therapist_id,
            current_session["session_date"],
        )
        prompt = build_prompt(current_session, previous_sessions, settings)
        summary, usage = await call_llm(prompt, settings)
        await supabase.update_session_summary(session_id, summary)
        await supabase.add_token_usage(therapist_id, month_start, usage["total_tokens"])
        await supabase.log_event(
            {
                "therapist_id": therapist_id,
                "client_id": current_session["client_id"],
                "session_id": session_id,
                "status": "done",
                "model": settings.llm_model,
                "input_tokens": usage["input_tokens"],
                "output_tokens": usage["output_tokens"],
                "total_tokens": usage["total_tokens"],
            }
        )
    except Exception as exc:
        await supabase.refund_quota(therapist_id, month_start)
        await supabase.log_event(
            {
                "therapist_id": therapist_id,
                "client_id": current_session["client_id"],
                "session_id": session_id,
                "status": "failed",
                "model": settings.llm_model,
                "error_message": str(exc)[:1000],
            }
        )
        raise

    return {
        "session_id": session_id,
        "client_id": current_session["client_id"],
        "summary": summary,
        "model": settings.llm_model,
        **usage,
        "cached": False,
    }
