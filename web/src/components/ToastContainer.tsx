import { useEffect } from "react";
import { create } from "zustand";

interface ToastItem {
  id: string;
  message: string;
  tone: "info" | "success" | "warning" | "error";
}

interface ToastState {
  toasts: ToastItem[];
  push: (message: string, tone?: ToastItem["tone"]) => void;
  dismiss: (id: string) => void;
}

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  push: (message, tone = "info") =>
    set((s) => ({
      toasts: [...s.toasts, { id: `${Date.now()}-${Math.random()}`, message, tone }]
    })),
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }))
}));

export function ToastContainer() {
  const { toasts, dismiss } = useToastStore();

  useEffect(() => {
    if (toasts.length === 0) return;
    const timer = setTimeout(() => dismiss(toasts[0].id), 4500);
    return () => clearTimeout(timer);
  }, [toasts, dismiss]);

  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-24 md:bottom-6 right-4 left-4 md:left-auto md:w-96 z-50 flex flex-col gap-2"
    >
      {toasts.map((t) => {
        const bg =
          t.tone === "success"
            ? "bg-teal-800 text-white"
            : t.tone === "warning"
              ? "bg-amber-700 text-white"
              : t.tone === "error"
                ? "bg-rose-800 text-white"
                : "bg-slate-800 text-white";
        return (
          <div
            key={t.id}
            role="status"
            className={`${bg} rounded-xl px-4 py-3 shadow-lg flex items-center justify-between gap-3 text-sm font-medium`}
          >
            <span>{t.message}</span>
            <button
              type="button"
              onClick={() => dismiss(t.id)}
              aria-label="Dismiss notification"
              className="touch-target px-2 rounded-lg hover:bg-white/20"
            >
              ✕
            </button>
          </div>
        );
      })}
    </div>
  );
}
