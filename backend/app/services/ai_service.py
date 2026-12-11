import json
from typing import List

from loguru import logger

from app.schemas.flashcard import FlashcardBase
from app.schemas.quiz import DifficultyEnum, QuizQuestionBase
from app.services.gemini_service import generate_with_gemini
from app.services.groq_service import generate_with_groq
from app.services.prompts import FLASHCARD_SYSTEM_PROMPT, QUIZ_SYSTEM_PROMPT


def _parse_json_list(raw_json: str) -> list[dict]:
    data = json.loads(raw_json)
    if isinstance(data, dict):
        for val in data.values():
            if isinstance(val, list):
                return val
        return [data]
    return data


async def _orchestrate_generation(system_prompt: str, user_prompt: str) -> list[dict]:
    """
    Attempts to generate JSON using Groq first. If it fails or returns invalid JSON,
    it falls back to Gemini.
    """
    try:
        logger.info("Attempting generation with Groq...")
        raw_json = await generate_with_groq(system_prompt, user_prompt)
        return _parse_json_list(raw_json)
    except Exception as groq_err:
        logger.warning(f"Groq generation failed: {groq_err}. Falling back to Gemini...")
        try:
            raw_json = await generate_with_gemini(system_prompt, user_prompt)
            return _parse_json_list(raw_json)
        except Exception as gemini_err:
            logger.error(f"Gemini fallback also failed: {gemini_err}")
            raise ValueError(
                "Both primary AI (Groq) and fallback AI (Gemini) failed to generate valid JSON."
            )


async def generate_flashcards(text: str, num_cards: int = 10) -> List[FlashcardBase]:
    user_prompt = f"Please generate {num_cards} flashcards based on this text:\n\n{text}"

    raw_data = await _orchestrate_generation(FLASHCARD_SYSTEM_PROMPT, user_prompt)

    validated_cards = []
    for item in raw_data:
        try:
            validated_cards.append(FlashcardBase(**item))
        except Exception as e:
            logger.warning(f"Skipping invalid flashcard item: {item}. Error: {e}")

    if not validated_cards:
        raise ValueError("AI did not return any valid flashcards matching the schema.")

    return validated_cards


async def generate_quiz(
    text: str, difficulty: DifficultyEnum, num_questions: int = 10
) -> List[QuizQuestionBase]:
    system_prompt = QUIZ_SYSTEM_PROMPT.format(difficulty=difficulty.value)
    user_prompt = (
        f"Please generate a {num_questions}-question quiz based on this text:\n\n{text}"
    )

    raw_data = await _orchestrate_generation(system_prompt, user_prompt)

    validated_questions = []
    for item in raw_data:
        try:
            validated_questions.append(QuizQuestionBase(**item))
        except Exception as e:
            logger.warning(f"Skipping invalid quiz question item: {item}. Error: {e}")

    if not validated_questions:
        raise ValueError(
            "AI did not return any valid quiz questions matching the schema."
        )

    return validated_questions
