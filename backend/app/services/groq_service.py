from groq import AsyncGroq, BadRequestError, NotFoundError, RateLimitError

from app.core.config import settings
from app.services.llm_utils import dedupe_models, extract_json, run_with_model_fallback

DEFAULT_GROQ_MODELS = (
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
)

_EXCLUDED_GROQ_TOKENS = ("whisper", "guard", "tts", "playai")

_groq_client: AsyncGroq | None = None


def _get_client() -> AsyncGroq:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured")
    global _groq_client
    if _groq_client is None:
        _groq_client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    return _groq_client


def _is_model_unavailable_error(err: Exception) -> bool:
    if isinstance(err, (NotFoundError, RateLimitError)):
        return True
    if isinstance(err, BadRequestError):
        msg = str(err).lower()
        return any(
            token in msg
            for token in (
                "model_not_found",
                "decommissioned",
                "does not exist",
                "not supported",
            )
        )
    return False


async def _discover_groq_models(
    client: AsyncGroq, already_tried: set[str]
) -> list[str]:
    """Queries Groq for active chat models not yet tried."""
    model_list = await client.models.list()
    candidates: list[str] = []
    for item in getattr(model_list, "data", []) or []:
        model_id = getattr(item, "id", "") or ""
        if not model_id or model_id in already_tried:
            continue
        lowered = model_id.lower()
        if any(tok in lowered for tok in _EXCLUDED_GROQ_TOKENS):
            continue
        candidates.append(model_id)
    return dedupe_models(candidates)


async def _generate_with_model(
    client: AsyncGroq, model_name: str, system_prompt: str, user_prompt: str
) -> str:
    kwargs = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "model": model_name,
        "temperature": 0.3,
        "response_format": {"type": "json_object"},
    }
    try:
        response = await client.chat.completions.create(**kwargs)
    except BadRequestError as err:
        if "response_format" not in str(err).lower():
            raise
        kwargs.pop("response_format", None)
        response = await client.chat.completions.create(**kwargs)

    content = response.choices[0].message.content or ""
    if not content.strip():
        raise ValueError(f"Groq model '{model_name}' returned an empty response.")
    return extract_json(content)


async def generate_with_groq(system_prompt: str, user_prompt: str) -> str:
    """
    Calls the Groq API as a fallback and returns raw JSON.
    Automatically falls back across active Groq models if a model ID is unavailable.
    """
    client = _get_client()
    return await run_with_model_fallback(
        provider_name="Groq",
        candidates=[settings.GROQ_MODEL, *DEFAULT_GROQ_MODELS],
        generate_fn=lambda model_name: _generate_with_model(
            client, model_name, system_prompt, user_prompt
        ),
        is_unavailable_fn=_is_model_unavailable_error,
        discover_fn=lambda tried: _discover_groq_models(client, tried),
    )
