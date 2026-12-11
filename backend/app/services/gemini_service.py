from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.config import settings
from app.services.llm_utils import dedupe_models, extract_json, run_with_model_fallback

DEFAULT_GEMINI_MODELS = (
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
)

_EXCLUDED_MODEL_TOKENS = (
    "embedding",
    "imagen",
    "veo",
    "tts",
    "audio",
    "image",
    "robotics",
    "computer-use",
    "aqa",
    "bisect",
)

_gemini_client: genai.Client | None = None


def _get_client() -> genai.Client:
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured")
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _gemini_client


def _is_model_unavailable_error(err: Exception) -> bool:
    if isinstance(err, APIError):
        status = (err.status or "").upper()
        if err.code in (404, 429) or status in ("NOT_FOUND", "RESOURCE_EXHAUSTED"):
            return True
        msg = (err.message or str(err)).lower()
        return any(
            token in msg
            for token in ("not found", "not supported", "does not exist", "deprecated")
        )
    return False


async def _discover_gemini_models(
    client: genai.Client, already_tried: set[str]
) -> list[str]:
    """Queries the Gemini API for active generateContent models not yet tried."""
    preferred: list[str] = []
    other: list[str] = []
    pager = await client.aio.models.list()
    async for model in pager:
        name = (model.name or "").removeprefix("models/")
        if not name.startswith("gemini-") or name in already_tried:
            continue
        lowered = name.lower()
        if any(tok in lowered for tok in _EXCLUDED_MODEL_TOKENS):
            continue
        actions = [a.lower() for a in (model.supported_actions or [])]
        if actions and "generatecontent" not in actions:
            continue
        if any(tok in lowered for tok in ("hydrogen", "flash-lite", "flash", "lite")):
            preferred.append(name)
        else:
            other.append(name)
    return dedupe_models([*preferred, *other])


async def _generate_with_model(
    client: genai.Client, model_name: str, system_prompt: str, user_prompt: str
) -> str:
    response = await client.aio.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.3,
            response_mime_type="application/json",
        ),
    )
    text = response.text or ""
    if not text.strip():
        raise ValueError(f"Gemini model '{model_name}' returned an empty response.")
    return extract_json(text)


async def generate_with_gemini(system_prompt: str, user_prompt: str) -> str:
    """
    Calls an active Google Gemini model via google-genai and returns raw JSON.
    Automatically falls back across supported Google models if a model ID is unavailable.
    """
    client = _get_client()
    return await run_with_model_fallback(
        provider_name="Gemini",
        candidates=[settings.GEMINI_MODEL, *DEFAULT_GEMINI_MODELS],
        generate_fn=lambda model_name: _generate_with_model(
            client, model_name, system_prompt, user_prompt
        ),
        is_unavailable_fn=_is_model_unavailable_error,
        discover_fn=lambda tried: _discover_gemini_models(client, tried),
    )
