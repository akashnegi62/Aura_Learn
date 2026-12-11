'use client';

import { Suspense, useEffect, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { api } from '@/lib/api';
import Loader from '@/components/ui/Loader';
import Card from '@/components/ui/Card';
import Button from '@/components/ui/Button';
import { useUserStore } from '@/store/useUserStore';
import './Flashcards.css';

interface Flashcard {
  id: string;
  document_id?: string;
  question: string;
  answer: string;
  explanation?: string;
  topic?: string;
}

interface FlashcardDeck {
  id: string;
  document_id: string;
  title: string;
  created_at?: string;
  flashcards: Flashcard[];
}

function FlashcardsContent() {
  const [decks, setDecks] = useState<FlashcardDeck[]>([]);
  const [activeDeck, setActiveDeck] = useState<FlashcardDeck | null>(null);
  const [loading, setLoading] = useState(true);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);

  const { user, isLoading: isUserLoading, anonymousDecks, anonymousFlashcards } = useUserStore();
  const router = useRouter();
  const searchParams = useSearchParams();
  const deckId = searchParams.get('deckId');

  useEffect(() => {
    if (isUserLoading) return;

    async function fetchDecks() {
      setLoading(true);
      if (!user) {
        const localDecks: FlashcardDeck[] =
          anonymousDecks.length > 0
            ? (anonymousDecks as unknown as FlashcardDeck[])
            : anonymousFlashcards && anonymousFlashcards.length > 0
              ? [
                  {
                    id: 'anonymous-deck',
                    document_id: 'anonymous-deck',
                    title: 'Study Deck',
                    flashcards: anonymousFlashcards as unknown as Flashcard[],
                  },
                ]
              : [];
        setDecks(localDecks);
        setLoading(false);
        return;
      }
      try {
        const res = await api.get('/flashcards/decks');
        setDecks(res.data.decks || []);
      } catch (err) {
        console.error("Failed to fetch flashcard decks", err);
      } finally {
        setLoading(false);
      }
    }
    fetchDecks();
  }, [user, isUserLoading, anonymousDecks, anonymousFlashcards]);

  useEffect(() => {
    if (loading) return;
    if (!deckId) {
      setActiveDeck(null);
      return;
    }
    const targetDeck = decks.find((d) => d.id === deckId || d.document_id === deckId);
    if (targetDeck) {
      setActiveDeck((prev) => {
        if (prev?.id === targetDeck.id) return prev;
        setCurrentIndex(0);
        setIsFlipped(false);
        return targetDeck;
      });
    }
  }, [loading, deckId, decks]);

  const openDeck = (deck: FlashcardDeck) => {
    setActiveDeck(deck);
    setCurrentIndex(0);
    setIsFlipped(false);
    router.push(`/flashcards?deckId=${encodeURIComponent(deck.id)}`);
  };

  const handleBackToDecks = () => {
    setActiveDeck(null);
    router.push('/flashcards');
  };

  if (loading) return <div className="center-page"><Loader text="Loading your decks..." /></div>;

  if (decks.length === 0) {
    return (
      <div className="center-page text-center animate-fade-in">
        <h2 className="text-heading-lg">No Decks Yet</h2>
        <p className="text-body-lg text-secondary mt-12 mb-20">Upload a document to generate your first deck.</p>
        <Button onClick={() => router.push('/upload')}>Start Composing</Button>
      </div>
    );
  }

  // DECKS LIST VIEW
  if (!activeDeck) {
    return (
      <div className="decks-page animate-fade-in">
        <header className="page-header text-center">
          <h1 className="text-heading-lg">Decks</h1>
        </header>

        <div className="deck-list">
          {decks.map((deck, i) => (
            <Card key={deck.id} variant="neutral" className="deck-list-item">
              <div>
                <h3 className="text-heading-sm">{deck.title || `Deck ${i + 1}`}</h3>
                <p className="text-secondary mt-8">{deck.flashcards.length} cards</p>
              </div>
              <Button variant="ghost" onClick={() => openDeck(deck)}>Study</Button>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  const cards = activeDeck.flashcards;

  if (cards.length === 0) {
    return (
      <div className="center-page text-center animate-fade-in">
        <h2 className="text-heading-lg">Empty Deck</h2>
        <p className="text-body-lg text-secondary mt-12 mb-20">This deck has no flashcards.</p>
        <Button onClick={handleBackToDecks}>Back to Decks</Button>
      </div>
    );
  }

  const handleNext = () => {
    setIsFlipped(false);
    setTimeout(() => {
      setCurrentIndex((prev) => (prev + 1) % cards.length);
    }, 150);
  };

  const handlePrev = () => {
    setIsFlipped(false);
    setTimeout(() => {
      setCurrentIndex((prev) => (prev - 1 + cards.length) % cards.length);
    }, 150);
  };

  const currentCard = cards[currentIndex];

  // ACTIVE DECK STUDY VIEW
  return (
    <div className="flashcards-page animate-fade-in">
      <header className="page-header text-center">
        <div className="deck-header-actions">
          <Button variant="ghost" onClick={handleBackToDecks}>
            Back to Decks
          </Button>
        </div>
        <h1 className="text-heading-lg">{activeDeck.title}</h1>
        <p className="text-secondary mt-12">{cards.length} cards in deck</p>
      </header>

      <div className="deck-container">
        <div
          className={`flashcard-3d-wrapper ${isFlipped ? 'flipped' : ''}`}
          onClick={() => setIsFlipped(!isFlipped)}
        >
          <div className="flashcard-inner">
            {/* Front of Card */}
            <div className="flashcard-face flashcard-front">
              <span className="tag">{currentCard.topic || 'General'}</span>
              <div className="card-content">
                <h2 className="text-heading-sm">{currentCard.question}</h2>
              </div>
              <p className="hint-text text-secondary">Click to flip</p>
            </div>

            {/* Back of Card */}
            <div className="flashcard-face flashcard-back">
              <div className="card-content">
                <h2 className="text-heading-sm">{currentCard.answer}</h2>
                {currentCard.explanation && (
                  <p className="explanation text-body">{currentCard.explanation}</p>
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="deck-controls">
          <Button variant="ghost" onClick={handlePrev}>Previous</Button>
          <div className="progress-text">{currentIndex + 1} of {cards.length}</div>
          <Button variant="filled" onClick={handleNext}>Next Card</Button>
        </div>
      </div>
    </div>
  );
}

export default function FlashcardsPage() {
  return (
    <Suspense fallback={<div className="center-page"><Loader text="Loading your decks..." /></div>}>
      <FlashcardsContent />
    </Suspense>
  );
}
