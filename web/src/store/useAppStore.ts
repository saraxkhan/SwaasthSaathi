import { create } from "zustand";
import { persist } from "zustand/middleware";

export type ThemeMode = "system" | "light" | "dark" | "contrast";

export interface UserProfile {
  id: number;
  email: string | null;
  phone: string | null;
  full_name: string;
  preferred_lang: "en" | "hi";
  large_text_pct: number;
  elder_mode: boolean;
  consent_accepted_at: string | null;
  is_demo: boolean;
}

interface ToastItem {
  id: string;
  message: string;
  tone: "info" | "success" | "warn" | "error";
}

interface AppState {
  user: UserProfile | null;
  activePatientId: number | null;
  theme: ThemeMode;
  textScalePct: 100 | 125 | 150;
  elderMode: boolean;
  voiceReminders: boolean;
  lastSyncedAt: string | null;
  onboardingDone: boolean;
  toasts: ToastItem[];
  setUser: (u: UserProfile | null) => void;
  setActivePatientId: (id: number | null) => void;
  setTheme: (t: ThemeMode) => void;
  setTextScalePct: (pct: 100 | 125 | 150) => void;
  setElderMode: (v: boolean) => void;
  setVoiceReminders: (v: boolean) => void;
  setLastSyncedAt: (iso: string) => void;
  setOnboardingDone: (v: boolean) => void;
  addToast: (message: string, tone?: ToastItem["tone"]) => void;
  removeToast: (id: string) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      user: null,
      activePatientId: null,
      theme: "system",
      textScalePct: 100,
      elderMode: false,
      voiceReminders: false,
      lastSyncedAt: null,
      onboardingDone: false,
      toasts: [],
      setUser: (user) => set({ user }),
      setActivePatientId: (activePatientId) => set({ activePatientId }),
      setTheme: (theme) => set({ theme }),
      setTextScalePct: (textScalePct) => set({ textScalePct }),
      setElderMode: (elderMode) => set({ elderMode }),
      setVoiceReminders: (voiceReminders) => set({ voiceReminders }),
      setLastSyncedAt: (lastSyncedAt) => set({ lastSyncedAt }),
      setOnboardingDone: (onboardingDone) => set({ onboardingDone }),
      addToast: (message, tone = "info") =>
        set((s) => ({
          toasts: [...s.toasts, { id: `${Date.now()}-${Math.random()}`, message, tone }]
        })),
      removeToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }))
    }),
    {
      name: "swasthsaathi-store",
      partialize: (s) => ({
        activePatientId: s.activePatientId,
        theme: s.theme,
        textScalePct: s.textScalePct,
        elderMode: s.elderMode,
        voiceReminders: s.voiceReminders,
        lastSyncedAt: s.lastSyncedAt,
        onboardingDone: s.onboardingDone
      })
    }
  )
);
