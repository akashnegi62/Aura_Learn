import sys
import types as py_types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.flashcards import get_flashcard_decks  # noqa: E402


class FlashcardDecksEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_anonymous_user_gets_empty_decks(self):
        db = MagicMock()
        res = await get_flashcard_decks(db=db, user_id=None)
        self.assertEqual(res, {"decks": []})
        db.execute.assert_not_called()

    async def test_groups_flashcards_into_separate_decks_per_document(self):
        doc2 = py_types.SimpleNamespace(
            id="doc-2",
            filename="physics.pdf",
            uploaded_at=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
        )
        doc1 = py_types.SimpleNamespace(
            id="doc-1",
            filename="biology.pdf",
            uploaded_at=datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc),
        )
        card_2a = py_types.SimpleNamespace(
            id="fc-2a",
            document_id="doc-2",
            question="F = ma?",
            answer="Newton's second law",
            explanation=None,
            topic="Mechanics",
        )
        card_1a = py_types.SimpleNamespace(
            id="fc-1a",
            document_id="doc-1",
            question="What is ATP?",
            answer="Energy currency",
            explanation=None,
            topic="Cells",
        )
        card_1b = py_types.SimpleNamespace(
            id="fc-1b",
            document_id="doc-1",
            question="What is DNA?",
            answer="Genetic material",
            explanation=None,
            topic="Genetics",
        )

        fake_result = MagicMock()
        fake_result.all.return_value = [
            (card_2a, doc2),
            (card_1a, doc1),
            (card_1b, doc1),
        ]
        db = MagicMock()
        db.execute = AsyncMock(return_value=fake_result)

        res = await get_flashcard_decks(db=db, user_id="user-123")
        decks = res["decks"]

        self.assertEqual(len(decks), 2)
        self.assertEqual(decks[0].id, "doc-2")
        self.assertEqual(decks[0].title, "physics.pdf")
        self.assertEqual([c.id for c in decks[0].flashcards], ["fc-2a"])

        self.assertEqual(decks[1].id, "doc-1")
        self.assertEqual(decks[1].title, "biology.pdf")
        self.assertEqual([c.id for c in decks[1].flashcards], ["fc-1a", "fc-1b"])


if __name__ == "__main__":
    unittest.main()
