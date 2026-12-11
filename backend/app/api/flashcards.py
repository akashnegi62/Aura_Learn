from collections import OrderedDict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.document import Document
from app.models.flashcard import Flashcard
from app.schemas.flashcard import (
    FlashcardDeckListResponse,
    FlashcardDeckResponse,
    FlashcardListResponse,
    FlashcardResponse,
)

router = APIRouter(prefix="/flashcards", tags=["Flashcards"])


@router.get("", response_model=FlashcardListResponse)
async def get_all_flashcards(
    document_id: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user_id: Optional[str] = Depends(get_current_user),
):
    if not user_id:
        return {"flashcards": []}

    query = select(Flashcard).where(Flashcard.user_id == user_id)
    if document_id:
        query = query.where(Flashcard.document_id == document_id)
    query = query.order_by(Flashcard.topic)

    result = await db.execute(query)
    cards = result.scalars().all()
    return {"deck_id": document_id, "flashcards": cards}


@router.get("/decks", response_model=FlashcardDeckListResponse)
async def get_flashcard_decks(
    db: AsyncSession = Depends(get_db),
    user_id: Optional[str] = Depends(get_current_user),
):
    if not user_id:
        return {"decks": []}

    result = await db.execute(
        select(Flashcard, Document)
        .join(Document, Flashcard.document_id == Document.id)
        .where(Flashcard.user_id == user_id)
        .order_by(Document.uploaded_at.desc(), Flashcard.id)
    )

    decks_by_doc: OrderedDict[str, FlashcardDeckResponse] = OrderedDict()
    for card, doc in result.all():
        if doc.id not in decks_by_doc:
            decks_by_doc[doc.id] = FlashcardDeckResponse(
                id=doc.id,
                document_id=doc.id,
                title=doc.filename or "Study Deck",
                created_at=doc.uploaded_at,
                flashcards=[],
            )
        decks_by_doc[doc.id].flashcards.append(FlashcardResponse.model_validate(card))

    return {"decks": list(decks_by_doc.values())}


@router.get("/{flashcard_id}", response_model=FlashcardResponse)
async def get_flashcard(
    flashcard_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: Optional[str] = Depends(get_current_user),
):
    query = select(Flashcard).where(Flashcard.id == flashcard_id)
    if user_id:
        query = query.where(Flashcard.user_id == user_id)

    result = await db.execute(query)
    card = result.scalar_one_or_none()
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found")
    return card
