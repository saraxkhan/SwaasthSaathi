import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { Bell, Download, Plus, Trash2 } from "lucide-react";
import { setLanguage } from "../i18n";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { apiFetch } from "../lib/api";
import { ThemeMode, useAppStore } from "../store/useAppStore";
import { useToastStore } from "../components/ToastContainer";

function urlBase64ToUint8Array(base64String: string) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

export default function MePage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { isIos, isInstalled } = usePwaInstall();

  const {
    theme,
    setTheme,
    textScalePct,
    setTextScalePct,
    elderMode,
    setElderMode,
    voiceReminders,
    setVoiceReminders,
    activePatientId,
    setActivePatientId,
    setUser
  } = useAppStore();

  const { data: patients } = useQuery({
    queryKey: ["patients"],
    queryFn: () => apiFetch<any[]>("/patients")
  });
  const patient = patients?.find((p) => p.id === activePatientId) || patients?.[0];

  const [newName, setNewName] = useState("");
  const [newAge, setNewAge] = useState("60");
  const [tz, setTz] = useState(patient?.timezone || "Asia/Kolkata");
  const [quietStart, setQuietStart] = useState(patient?.quiet_start || "22:30");
  const [quietEnd, setQuietEnd] = useState(patient?.quiet_end || "06:30");
  const [morningSlot, setMorningSlot] = useState(patient?.slot_times?.["0"] || "08:00");
  const [afternoonSlot, setAfternoonSlot] = useState(patient?.slot_times?.["1"] || "14:00");
  const [eveningSlot, setEveningSlot] = useState(patient?.slot_times?.evening || "20:00");
  const [nightSlot, setNightSlot] = useState(patient?.slot_times?.["2"] || "21:00");

  const addPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    try {
      const p = await apiFetch<any>("/patients", {
        method: "POST",
        body: JSON.stringify({
          name: newName.trim(),
          age: newAge ? Number(newAge) : null,
          timezone: tz
        })
      });
      setActivePatientId(p.id);
      setNewName("");
      qc.invalidateQueries({ queryKey: ["patients"] });
      pushToast("Patient added.", "success");
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    }
  };

  const savePatientSettings = async () => {
    if (!patient) return;
    try {
      await apiFetch(`/patients/${patient.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          timezone: tz,
          quiet_start: quietStart,
          quiet_end: quietEnd,
          slot_times: { "0": morningSlot, "1": afternoonSlot, evening: eveningSlot, "2": nightSlot }
        })
      });
      qc.invalidateQueries({ queryKey: ["patients"] });
      pushToast("Reminder preferences saved.", "success");
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    }
  };

  const pauseReminders24h = async () => {
    if (!patient) return;
    const until = new Date(Date.now() + 24 * 3600 * 1000).toISOString();
    await apiFetch(`/patients/${patient.id}`, {
      method: "PATCH",
      body: JSON.stringify({ paused_until: until })
    });
    pushToast("All reminders paused for 24 hours.", "info");
  };

  const enablePush = async () => {
    if (!("Notification" in window) || !("serviceWorker" in navigator)) {
      pushToast("Push notifications are not supported in this browser.", "warning");
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm !== "granted") {
      pushToast("Notification permission was not granted.", "warning");
      return;
    }
    try {
      const keyRes = await apiFetch<{ public_key: string; configured: boolean }>("/push/vapid-public-key");
      if (!keyRes.configured) {
        pushToast("Browser notifications permitted (server VAPID keys in dry-run).", "info");
        return;
      }
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(keyRes.public_key)
      });
      const json = sub.toJSON();
      await apiFetch("/push/subscribe", {
        method: "POST",
        body: JSON.stringify({
          endpoint: json.endpoint,
          p256dh: json.keys?.p256dh || "",
          auth: json.keys?.auth || "",
          patient_id: patient?.id || null
        })
      });
      pushToast("Push reminders enabled!", "success");
    } catch (err: any) {
      pushToast(err.message || "Could not subscribe to push.", "warning");
    }
  };

  const exportAccount = async () => {
    const data = await apiFetch("/me/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "swasthsaathi_account_export.json";
    a.click();
  };

  const logout = async () => {
    await apiFetch("/auth/logout", { method: "POST" });
    setUser(null);
    navigate("/welcome");
  };

  const deleteAccount = async () => {
    const typed = window.prompt(t("me.deleteConfirmPrompt"));
    if (typed !== "DELETE") return;
    await apiFetch("/me", { method: "DELETE" });
    setUser(null);
    pushToast("Account and all records permanently deleted.", "info");
    navigate("/welcome");
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("me.title")}</h1>

      {/* Active patient & creation */}
      <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-4">
        <h2 className="font-bold text-lg">{t("me.activePatient")}</h2>
        {patients && patients.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {patients.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setActivePatientId(p.id)}
                className={`touch-target px-4 py-2 rounded-xl border font-semibold text-sm ${
                  (patient?.id || 0) === p.id
                    ? "bg-teal-700 text-white border-teal-700"
                    : "border-[var(--ss-border)]"
                }`}
              >
                {p.name} {p.age ? `(${p.age})` : ""}
              </button>
            ))}
          </div>
        )}
        <form onSubmit={addPatient} className="flex flex-wrap gap-2 items-end">
          <div className="flex-1 min-w-[160px]">
            <label className="block text-xs font-semibold mb-1">{t("me.addPatient")}</label>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Patient name"
              className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
            />
          </div>
          <div className="w-24">
            <label className="block text-xs font-semibold mb-1">Age</label>
            <input
              type="number"
              min={1}
              max={120}
              value={newAge}
              onChange={(e) => setNewAge(e.target.value)}
              className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
            />
          </div>
          <button
            type="submit"
            className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white font-semibold inline-flex items-center gap-1"
          >
            <Plus className="w-4 h-4" /> Add
          </button>
        </form>
      </section>

      {/* Push, quiet hours & configurable slot times */}
      {patient && (
        <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="font-bold text-lg">{t("me.pushAlerts")}</h2>
            <button
              type="button"
              onClick={enablePush}
              className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <Bell className="w-4 h-4" /> {t("me.enablePush")}
            </button>
          </div>
          {isIos && !isInstalled && (
            <p className="text-xs rounded-xl bg-amber-50 border border-amber-200 text-amber-950 p-3">
              {t("app.iosInstallHint")}
            </p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold mb-1">{t("me.timezone")}</label>
              <input
                type="text"
                value={tz}
                onChange={(e) => setTz(e.target.value)}
                className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Quiet start</label>
              <input
                type="time"
                value={quietStart}
                onChange={(e) => setQuietStart(e.target.value)}
                className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Quiet end</label>
              <input
                type="time"
                value={quietEnd}
                onChange={(e) => setQuietEnd(e.target.value)}
                className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
            </div>
          </div>
          <div>
            <p className="text-xs font-semibold mb-1.5">{t("me.slotTimes")}</p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {[
                { label: "Morning", val: morningSlot, set: setMorningSlot },
                { label: "Afternoon", val: afternoonSlot, set: setAfternoonSlot },
                { label: "Evening", val: eveningSlot, set: setEveningSlot },
                { label: "Bedtime", val: nightSlot, set: setNightSlot }
              ].map((s) => (
                <label key={s.label} className="text-xs">
                  <span className="block text-[var(--ss-muted)] mb-0.5">{s.label}</span>
                  <input
                    type="time"
                    value={s.val}
                    onChange={(e) => s.set(e.target.value)}
                    className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-2 text-sm"
                  />
                </label>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={savePatientSettings}
              className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold"
            >
              {t("common.save")}
            </button>
            <button
              type="button"
              onClick={pauseReminders24h}
              className="touch-target px-4 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-semibold"
            >
              Pause reminders 24h
            </button>
          </div>
        </section>
      )}

      {/* Accessibility & preferences */}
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

        <label className="flex items-center gap-3 cursor-pointer">
          <input
            type="checkbox"
            checked={voiceReminders}
            onChange={(e) => setVoiceReminders(e.target.checked)}
            className="w-5 h-5 accent-teal-700"
          />
          <span className="font-medium text-sm">{t("me.voiceReminders")}</span>
        </label>

        <div className="pt-2 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={exportAccount}
            className="touch-target px-4 py-2 rounded-xl border border-[var(--ss-border)] font-semibold inline-flex items-center gap-1.5 text-sm"
          >
            <Download className="w-4 h-4" /> {t("me.exportAccount")}
          </button>
          <button
            type="button"
            onClick={logout}
            className="touch-target px-4 py-2 rounded-xl border border-[var(--ss-border)] font-semibold text-sm"
          >
            {t("auth.logout")}
          </button>
          <button
            type="button"
            onClick={deleteAccount}
            className="touch-target px-4 py-2 rounded-xl border border-rose-700 text-rose-700 dark:text-rose-300 font-semibold inline-flex items-center gap-1.5 text-sm"
          >
            <Trash2 className="w-4 h-4" /> {t("me.deleteAccount")}
          </button>
        </div>
      </section>
    </div>
  );
}
