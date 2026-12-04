import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { apiFetch } from "../lib/api";
import { setLanguage } from "../i18n";
import { useAppStore } from "../store/useAppStore";
import { useToastStore } from "../components/ToastContainer";

export default function OnboardingPage() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const setActivePatientId = useAppStore((s) => s.setActivePatientId);
  const pushToast = useToastStore((s) => s.push);

  const [step, setStep] = useState(1);
  const [name, setName] = useState("");
  const [age, setAge] = useState("60");
  const [busy, setBusy] = useState(false);

  const createPatient = async (goTo: string) => {
    if (!name.trim()) {
      nav(goTo);
      return;
    }
    setBusy(true);
    try {
      const p = await apiFetch<{ id: number }>("/patients", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          age: age ? Number(age) : null,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata"
        })
      });
      setActivePatientId(p.id);
      nav(goTo);
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-slate-50 dark:bg-slate-950">
      <div className="max-w-md w-full rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-6 space-y-5 shadow-sm">
        <div className="flex justify-between items-center text-xs text-slate-500">
          <span>Step {step} / 3</span>
          <button type="button" onClick={() => nav("/today")} className="underline">
            {t("onboarding.skip")}
          </button>
        </div>

        {step === 1 && (
          <div className="space-y-4">
            <h1 className="text-xl font-bold">{t("onboarding.step1Title")}</h1>
            <div className="grid grid-cols-2 gap-3">
              {(["en", "hi"] as const).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  onClick={() => setLanguage(lang)}
                  className={`touch-target rounded-xl border-2 p-4 font-semibold ${
                    i18n.language === lang
                      ? "border-teal-700 bg-teal-50 text-teal-900"
                      : "border-slate-200 dark:border-slate-700"
                  }`}
                >
                  {lang === "en" ? "English" : "हिन्दी (Hindi)"}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setStep(2)}
              className="w-full touch-target rounded-xl bg-teal-700 text-white font-semibold py-3"
            >
              {t("onboarding.next")}
            </button>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <h1 className="text-xl font-bold">{t("onboarding.step2Title")}</h1>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              {t("app.disclaimer")}
            </p>
            <p className="text-xs text-slate-500 leading-relaxed">{t("auth.consentLabel")}</p>
            <button
              type="button"
              onClick={() => setStep(3)}
              className="w-full touch-target rounded-xl bg-teal-700 text-white font-semibold py-3"
            >
              {t("onboarding.next")}
            </button>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <h1 className="text-xl font-bold">{t("onboarding.step3Title")}</h1>
            <div className="space-y-3">
              <div>
                <label className="block text-sm font-medium mb-1">Patient name</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Ramesh Kumar"
                  className="w-full touch-target rounded-xl border border-slate-300 dark:border-slate-600 bg-transparent px-3.5 py-2.5"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Age</label>
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={age}
                  onChange={(e) => setAge(e.target.value)}
                  className="w-full touch-target rounded-xl border border-slate-300 dark:border-slate-600 bg-transparent px-3.5 py-2.5"
                />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => createPatient("/scan")}
                className="w-full touch-target rounded-xl bg-teal-700 text-white font-semibold py-3"
              >
                {t("nav.scan")}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => createPatient("/today")}
                className="w-full touch-target rounded-xl border border-slate-300 dark:border-slate-600 font-semibold py-3"
              >
                {t("onboarding.finish")}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
