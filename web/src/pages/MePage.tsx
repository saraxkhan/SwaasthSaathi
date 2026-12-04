import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { setLanguage } from "../i18n";
import { apiFetch } from "../lib/api";
import { ThemeMode, useAppStore } from "../store/useAppStore";

export default function MePage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const {
    theme,
    setTheme,
    textScalePct,
    setTextScalePct,
    elderMode,
    setElderMode,
    setUser,
    addToast
  } = useAppStore();

  const logout = async () => {
    await apiFetch("/api/v1/auth/logout", { method: "POST" });
    setUser(null);
    navigate("/welcome");
  };

  const deleteAccount = async () => {
    const typed = window.prompt(t("me.deleteConfirmPrompt"));
    if (typed !== "DELETE") return;
    await apiFetch("/api/v1/me", { method: "DELETE" });
    setUser(null);
    addToast("Account and all records permanently deleted.", "info");
    navigate("/welcome");
  };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{t("me.title")}</h1>
      <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-4">
        <div>
          <label className="block text-sm font-semibold mb-2">{t("me.language")}</label>
          <div className="flex gap-2">
            {(["en", "hi"] as const).map((lng) => (
              <button
                key={lng}
                type="button"
                onClick={() => setLanguage(lng)}
                className={`touch-target px-4 py-2 rounded-xl font-semibold border ${
                  i18n.language === lng
                    ? "bg-teal-700 text-white border-teal-700"
                    : "border-[var(--ss-border)]"
                }`}
              >
                {lng === "en" ? "English" : "हिन्दी"}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-sm font-semibold mb-2">{t("me.textSize")}</label>
          <div className="flex gap-2">
            {([100, 125, 150] as const).map((pct) => (
              <button
                key={pct}
                type="button"
                onClick={() => setTextScalePct(pct)}
                className={`touch-target px-4 py-2 rounded-xl font-semibold border ${
                  textScalePct === pct
                    ? "bg-teal-700 text-white border-teal-700"
                    : "border-[var(--ss-border)]"
                }`}
              >
                {pct}%
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-sm font-semibold mb-2">{t("me.theme")}</label>
          <div className="flex flex-wrap gap-2">
            {(["system", "light", "dark", "contrast"] as ThemeMode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setTheme(m)}
                className={`touch-target px-3 py-2 rounded-xl font-semibold border text-sm ${
                  theme === m
                    ? "bg-teal-700 text-white border-teal-700"
                    : "border-[var(--ss-border)]"
                }`}
              >
                {m}
              </button>
            ))}
          </div>
        </div>

        <label className="flex items-center gap-3 cursor-pointer">
          <input
            type="checkbox"
            checked={elderMode}
            onChange={(e) => setElderMode(e.target.checked)}
            className="w-5 h-5 accent-teal-700"
          />
          <span className="font-medium text-sm">{t("me.elderMode")}</span>
        </label>

        <div className="pt-2 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={logout}
            className="touch-target px-4 py-2 rounded-xl border border-[var(--ss-border)] font-semibold"
          >
            {t("auth.logout")}
          </button>
          <button
            type="button"
            onClick={deleteAccount}
            className="touch-target px-4 py-2 rounded-xl border border-rose-700 text-rose-700 dark:text-rose-300 font-semibold"
          >
            {t("me.deleteAccount")}
          </button>
        </div>
      </section>
    </div>
  );
}
