import { create } from 'zustand';
import { User } from '@supabase/supabase-js';
import { supabase } from '@/lib/supabase';

export interface AnonymousDeck {
  id: string;
  document_id: string;
  title: string;
  created_at?: string;
  flashcards: Record<string, unknown>[];
}

interface UserState {
  user: User | null;
  isLoading: boolean;
  anonymousQuiz: Record<string, unknown> | null;
  anonymousQuizzes: Record<string, unknown>[];
  anonymousFlashcards: Record<string, unknown>[] | null;
  anonymousDecks: AnonymousDeck[];
  setUser: (user: User | null) => void;
  setAnonymousQuiz: (quiz: Record<string, unknown> | null) => void;
  setAnonymousFlashcards: (cards: Record<string, unknown>[] | null) => void;
  addAnonymousDeck: (deck: AnonymousDeck) => void;
  initializeUser: () => Promise<void>;
  signOut: () => Promise<void>;
}

export const useUserStore = create<UserState>((set) => ({
  user: null,
  isLoading: true,
  anonymousQuiz: null,
  anonymousQuizzes: [],
  anonymousFlashcards: null,
  anonymousDecks: [],
  setUser: (user) => set({ user }),
  setAnonymousQuiz: (quiz) =>
    set((state) => ({
      anonymousQuiz: quiz,
      anonymousQuizzes: quiz
        ? [quiz, ...state.anonymousQuizzes.filter((q) => q.id !== quiz.id)]
        : [],
    })),
  setAnonymousFlashcards: (cards) => set({ anonymousFlashcards: cards }),
  addAnonymousDeck: (deck) =>
    set((state) => ({
      anonymousFlashcards: deck.flashcards,
      anonymousDecks: [
        deck,
        ...state.anonymousDecks.filter((d) => d.id !== deck.id),
      ],
    })),
  initializeUser: async () => {
    try {
      const { data: { session } } = await supabase.auth.getSession();
      set({ user: session?.user ?? null, isLoading: false });

      // Listen for auth changes
      supabase.auth.onAuthStateChange((_event, session) => {
        set({ user: session?.user ?? null });
      });
    } catch (error) {
      console.error("Failed to initialize user session:", error);
      set({ isLoading: false });
    }
  },
  signOut: async () => {
    await supabase.auth.signOut();
    set({ user: null });
  },
}));
