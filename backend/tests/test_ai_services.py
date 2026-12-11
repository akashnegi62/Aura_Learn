import json
import sys
import types as py_types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from google.genai.errors import ClientError  # noqa: E402
from groq import NotFoundError  # noqa: E402
import httpx  # noqa: E402

from app.schemas.quiz import DifficultyEnum  # noqa: E402
from app.services import ai_service, gemini_service, groq_service  # noqa: E402


def _make_gemini_404(model_name: str) -> ClientError:
    return ClientError(
        404,
        {
            "error": {
                "code": 404,
                "message": f"models/{model_name} is not found for API version v1beta",
                "status": "NOT_FOUND",
            }
        },
    )


def _make_gemini_403() -> ClientError:
    return ClientError(
        403,
        {
            "error": {
                "code": 403,
                "message": "API key not valid",
                "status": "PERMISSION_DENIED",
            }
        },
    )


def _make_gemini_429(model_name: str) -> ClientError:
    return ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": f"Quota exceeded for model {model_name} on Free Tier (limit: 0)",
                "status": "RESOURCE_EXHAUSTED",
            }
        },
    )


def _make_groq_404(model_name: str) -> NotFoundError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(404, request=request)
    return NotFoundError(
        f"Error code: 404 - model `{model_name}` does not exist",
        response=response,
        body={"error": {"code": "model_not_found"}},
    )


class _AsyncPager:
    def __init__(self, items):
        self._items = list(items)

    def __aiter__(self):
        self._idx = 0
        return self

    async def __anext__(self):
        if self._idx >= len(self._items):
            raise StopAsyncIteration
        item = self._items[self._idx]
        self._idx += 1
        return item


class AIServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_orchestrator_uses_groq_first_and_skips_gemini_on_success(self):
        groq_mock = AsyncMock(
            return_value=json.dumps(
                {
                    "flashcards": [
                        {
                            "question": "What is ATP?",
                            "answer": "Cellular energy currency",
                            "explanation": "Stores energy in phosphate bonds.",
                            "topic": "Biology",
                        }
                    ]
                }
            )
        )
        gemini_mock = AsyncMock()

        with (
            patch.object(ai_service, "generate_with_groq", groq_mock),
            patch.object(ai_service, "generate_with_gemini", gemini_mock),
        ):
            cards = await ai_service.generate_flashcards("ATP drives cell work.", 1)

        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0].question, "What is ATP?")
        groq_mock.assert_awaited_once()
        gemini_mock.assert_not_awaited()

    async def test_orchestrator_falls_back_to_gemini_when_groq_fails(self):
        groq_mock = AsyncMock(side_effect=RuntimeError("Groq unavailable"))
        gemini_mock = AsyncMock(
            return_value=json.dumps(
                [
                    {
                        "question": "Which organelle produces ATP?",
                        "options": ["Mitochondria", "Ribosome", "Golgi", "Lysosome"],
                        "answer": "Mitochondria",
                        "explanation": "Oxidative phosphorylation occurs there.",
                    }
                ]
            )
        )

        with (
            patch.object(ai_service, "generate_with_groq", groq_mock),
            patch.object(ai_service, "generate_with_gemini", gemini_mock),
        ):
            questions = await ai_service.generate_quiz(
                "Mitochondria produce ATP.", DifficultyEnum.easy, 1
            )

        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0].answer, "Mitochondria")
        groq_mock.assert_awaited_once()
        gemini_mock.assert_awaited_once()

    async def test_gemini_uses_configured_google_model(self):
        calls = []

        async def fake_generate_content(*, model, contents, config):
            calls.append((model, contents, config))
            return py_types.SimpleNamespace(
                text=json.dumps(
                    [
                        {
                            "question": "What is ATP?",
                            "answer": "Cellular energy currency",
                            "explanation": "Stores energy in phosphate bonds.",
                            "topic": "Biology",
                        }
                    ]
                )
            )

        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(
            side_effect=fake_generate_content
        )

        with patch.object(gemini_service, "_get_client", return_value=fake_client):
            raw = await gemini_service.generate_with_gemini("flashcards sys", "ATP")

        self.assertIn("What is ATP?", raw)
        self.assertEqual(calls[0][0], gemini_service.settings.GEMINI_MODEL)
        self.assertEqual(calls[0][2].response_mime_type, "application/json")
        self.assertEqual(calls[0][2].system_instruction, "flashcards sys")

    async def test_gemini_falls_back_on_404_and_discovers_active_model(self):
        attempted = []

        async def fake_generate_content(*, model, contents, config):
            attempted.append(model)
            if model != "gemini-4-flash-live":
                raise _make_gemini_404(model)
            return py_types.SimpleNamespace(text=json.dumps([{"ok": True}]))

        listed_models = [
            py_types.SimpleNamespace(
                name="models/gemini-embedding-001",
                supported_actions=["embedContent"],
            ),
            py_types.SimpleNamespace(
                name="models/gemini-4-flash-live",
                supported_actions=["generateContent"],
            ),
        ]

        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(
            side_effect=fake_generate_content
        )
        fake_client.aio.models.list = AsyncMock(return_value=_AsyncPager(listed_models))

        with patch.object(gemini_service, "_get_client", return_value=fake_client):
            raw = await gemini_service.generate_with_gemini("sys", "usr")

        self.assertEqual(json.loads(raw), [{"ok": True}])
        self.assertEqual(attempted[-1], "gemini-4-flash-live")
        self.assertNotIn("gemini-embedding-001", attempted)

    async def test_gemini_does_not_retry_on_403_auth_error(self):
        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(
            side_effect=_make_gemini_403()
        )
        fake_client.aio.models.list = AsyncMock()

        with patch.object(gemini_service, "_get_client", return_value=fake_client):
            with self.assertRaises(ClientError):
                await gemini_service.generate_with_gemini("sys", "usr")

        self.assertEqual(fake_client.aio.models.generate_content.await_count, 1)
        fake_client.aio.models.list.assert_not_awaited()

    async def test_gemini_falls_back_on_429_quota_exceeded(self):
        attempted = []

        async def fake_generate_content(*, model, contents, config):
            attempted.append(model)
            if model == "gemini-4-hydrogen":
                raise _make_gemini_429(model)
            return py_types.SimpleNamespace(text=json.dumps([{"question": "DNA?"}]))

        fake_client = MagicMock()
        fake_client.aio.models.generate_content = AsyncMock(
            side_effect=fake_generate_content
        )

        with patch.object(gemini_service, "_get_client", return_value=fake_client):
            raw = await gemini_service.generate_with_gemini("sys", "DNA stores info.")

        self.assertIn("DNA?", raw)
        self.assertEqual(attempted, ["gemini-4-hydrogen", "gemini-3.5-flash-lite"])

    async def test_groq_falls_back_on_404_and_discovers_active_model(self):
        attempted = []

        async def fake_create(**kwargs):
            model = kwargs["model"]
            attempted.append(model)
            if model != "discovered-llama-chat":
                raise _make_groq_404(model)
            msg = py_types.SimpleNamespace(
                content=json.dumps({"items": [{"question": "Q", "answer": "A"}]})
            )
            return py_types.SimpleNamespace(choices=[py_types.SimpleNamespace(message=msg)])

        fake_client = MagicMock()
        fake_client.chat.completions.create = AsyncMock(side_effect=fake_create)
        fake_client.models.list = AsyncMock(
            return_value=py_types.SimpleNamespace(
                data=[
                    py_types.SimpleNamespace(id="whisper-large-v3"),
                    py_types.SimpleNamespace(id="discovered-llama-chat"),
                ]
            )
        )

        with patch.object(groq_service, "_get_client", return_value=fake_client):
            raw = await groq_service.generate_with_groq("sys", "usr")

        self.assertIn('"question": "Q"', raw)
        self.assertEqual(attempted[-1], "discovered-llama-chat")
        self.assertNotIn("whisper-large-v3", attempted)


if __name__ == "__main__":
    unittest.main()
