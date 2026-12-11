import re
from collections.abc import Awaitable, Callable, Iterable
from loguru import logger


def extract_json(text: str) -> str:
    """Extracts JSON from markdown code blocks if present."""
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if match:
        return match.group(1).strip()
    return text.strip()


def dedupe_models(models: Iterable[str]) -> list[str]:
    """Returns non-empty model identifiers in order without duplicates."""
    seen: set[str] = set()
    ordered: list[str] = []
    for model in models:
        cleaned = (model or "").strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return ordered


async def run_with_model_fallback(
    provider_name: str,
    candidates: Iterable[str],
    generate_fn: Callable[[str], Awaitable[str]],
    is_unavailable_fn: Callable[[Exception], bool],
    discover_fn: Callable[[set[str]], Awaitable[list[str]]],
) -> str:
    """Tries candidate models in order, then falls back to dynamically discovered models."""
    tried: set[str] = set()
    last_err: Exception | None = None

    for model_name in dedupe_models(candidates):
        tried.add(model_name)
        try:
            return await generate_fn(model_name)
        except Exception as err:
            if not is_unavailable_fn(err):
                raise
            logger.warning(f"{provider_name} model '{model_name}' unavailable: {err}")
            last_err = err

    for model_name in await discover_fn(tried):
        try:
            logger.info(f"Retrying with discovered {provider_name} model '{model_name}'...")
            return await generate_fn(model_name)
        except Exception as err:
            if not is_unavailable_fn(err):
                raise
            logger.warning(
                f"Discovered {provider_name} model '{model_name}' unavailable: {err}"
            )
            last_err = err

    if last_err is not None:
        raise last_err
    raise ValueError(f"No supported {provider_name} models were available.")
