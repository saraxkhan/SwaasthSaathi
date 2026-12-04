import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Languages, ShieldCheck, Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";
import { setLanguage } from "../i18n";
import { apiFetch } from "../lib/api";
import { useAppStore } from "../store/useAppStore";
import { DisclaimerFooter } from "../components/DisclaimerFooter";

export default function WelcomePage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { setUser, setActivePatientId, addToast } = useAppStore();
  const [mode, setMode] = useState<"login" | "signup" | "otp">("login");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [devOtp, setDevOtp] = useState("");
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleDemo = async () => {
    setLoading(true);
    try {
      const res = await apiFetch("/api/v1/auth/demo", { method: "POST" });
      if (res.csrf_token) localStorage.setItem("ss_csrf", res.csrf_token);
      setUser(res.user);
      if (res.patient_id) setActivePatientId(res.patient_id);
      navigate("/today");
    } catch (e: any) {
      addToast(e.message || t("common.error"), "error");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "signup" && !consent) {
      addToast(t("auth.consentRequired"), "warn");
      return;
    }
    setLoading(true);
    try {
      let res: any;
      if (mode === "login") {
        res = await apiFetch("/api/v1/auth/login", {
          method: "POST",
          body: JSON.stringify({ identifier, password })
        });
      } else if (mode === "signup") {
        const isEmail = identifier.includes("@");
        res = await apiFetch("/api/v1/auth/signup", {
          method: "POST",
          body: JSON.stringify({
            email: isEmail ? identifier : null,
            phone: isEmail ? null : identifier,
            password,
            full_name: fullName,
            preferred_lang: i18n.language === "hi" ? "hi" : "en",
            consent_accepted: consent
          })
        });
      } else {
        res = await apiFetch("/api/v1/auth/otp/verify", {
          method: "POST",
          body: JSON.stringify({
            identifier,
            code: otpCode,
            full_name: fullName,
            consent_accepted: true
          })
        });
      }
      if (res.csrf_token) localStorage.setItem("ss_csrf", res.csrf_token);
      setUser(res.user);
      navigate(mode === "signup" ? "/onboarding" : "/today");
    } catch (err: any) {
      addToast(err.message || t("common.error"), "error");
    } finally {
      setLoading(false);
    }
  };

  const sendOtp = async () => {
    if (!identifier) return;
    try {
      const res = await apiFetch("/api/v1/auth/otp/request", {
        method: "POST",
        body: JSON.stringify({ identifier })
      });
      if (res.dev_otp) setDevOtp(res.dev_otp);
      addToast("OTP sent", "success");
    } catch (err: any) {
      addToast(err.message, "error");
    }
  };

  return (
    <div className="min-h-screen bg-[var(--ss-bg)] text-[var(--ss-text)] px-4 py-6 flex flex-col justify-between max-w-lg mx-auto">
      <div>
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2.5">
            <img src="/icons/icon-192.png" alt="" className="w-10 h-10 rounded-xl" />
            <span className="text-xl font-bold text-teal-800 dark:text-teal-300">
              {t("app.name")}
            </span>
          </div>
          <button
            type="button"
            onClick={() => setLanguage(i18n.language === "hi" ? "en" : "hi")}
            className="touch-target px-3 py-1.5 rounded-xl border border-[var(--ss-border)] text-sm font-semibold inline-flex items-center gap-1.5"
          >
            <Languages className="w-4 h-4" aria-hidden="true" />
            <span>{i18n.language === "hi" ? "English" : "हिन्दी"}</span>
          </button>
        </div>

        <section className="rounded-2xl bg-[var(--ss-surface)] border border-[var(--ss-border)] p-5 shadow-sm mb-5">
          <h1 className="text-2xl font-bold leading-snug">{t("auth.welcomeTitle")}</h1>
          <p className="mt-2 text-sm text-[var(--ss-muted)]">{t("auth.welcomeSubtitle")}</p>
          <ul className="mt-4 space-y-2 text-sm">
            <li className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-teal-700 shrink-0" aria-hidden="true" />
              <span>Human-reviewed prescription OCR (English + Hindi)</span>
            </li>
            <li className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-teal-700 shrink-0" aria-hidden="true" />
              <span>Offline schedule &amp; DPDP-first privacy (export or delete anytime)</span>
            </li>
          </ul>
          <button
            type="button"
            onClick={handleDemo}
            disabled={loading}
            className="mt-4 w-full touch-target rounded-xl bg-teal-50 dark:bg-teal-950 border border-teal-600 text-teal-900 dark:text-teal-100 font-semibold px-4 py-3 flex items-center justify-center gap-2"
          >
            <Sparkles className="w-4 h-4" aria-hidden="true" />
            <span>{t("auth.tryDemo")}</span>
          </button>
        </section>

        <section className="rounded-2xl bg-[var(--ss-surface)] border border-[var(--ss-border)] p-5 shadow-sm">
          <div className="flex gap-2 mb-4" role="tablist">
            {(["login", "signup", "otp"] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                onClick={() => setMode(m)}
                className={`flex-1 touch-target rounded-xl text-sm font-semibold px-3 py-2 ${
                  mode === m
                    ? "bg-teal-700 text-white"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200"
                }`}
              >
                {m === "login" ? t("auth.signIn") : m === "signup" ? t("auth.signUp") : t("auth.otpLogin")}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-3">
            {mode !== "login" && (
              <div>
                <label className="block text-sm font-medium mb-1" htmlFor="fullName">
                  {t("auth.fullName")}
                </label>
                <input
                  id="fullName"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 py-2"
                />
              </div>
            )}

            <div>
              <label className="block text-sm font-medium mb-1" htmlFor="identifier">
                {t("auth.emailOrPhone")}
              </label>
              <input
                id="identifier"
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="name@example.com or +9198..."
                className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 py-2"
              />
            </div>

            {mode !== "otp" ? (
              <div>
                <label className="block text-sm font-medium mb-1" htmlFor="password">
                  {t("auth.password")}
                </label>
                <input
                  id="password"
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 py-2"
                />
              </div>
            ) : (
              <div className="space-y-2">
                <button
                  type="button"
                  onClick={sendOtp}
                  className="touch-target w-full rounded-xl border border-teal-700 text-teal-800 dark:text-teal-200 font-semibold px-4 py-2"
                >
                  {t("auth.sendOtp")}
                </button>
                {devOtp && (
                  <p className="text-xs font-mono bg-amber-50 text-amber-900 p-2 rounded-lg">
                    {t("auth.devOtpHint")}: <strong>{devOtp}</strong>
                  </p>
                )}
                <label className="block text-sm font-medium mb-1" htmlFor="otp">
                  {t("auth.otpCode")}
                </label>
                <input
                  id="otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  required
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 py-2"
                />
              </div>
            )}

            {mode === "signup" && (
              <label className="flex items-start gap-2.5 text-xs text-[var(--ss-muted)] cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                  className="mt-0.5 w-5 h-5 accent-teal-700"
                />
                <span>{t("auth.consentLabel")}</span>
              </label>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full touch-target rounded-xl bg-teal-700 hover:bg-teal-800 text-white font-semibold px-4 py-3"
            >
              {mode === "login" ? t("auth.signIn") : mode === "signup" ? t("auth.signUp") : t("auth.verifyOtp")}
            </button>
          </form>
        </section>
      </div>
      <DisclaimerFooter />
    </div>
  );
}
