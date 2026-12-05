import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  BellRing,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Flame,
  HelpCircle,
  MessageCircle,
  PauseCircle,
  RefreshCw,
  SkipForward,
  Sparkles,
  Undo2,
  Volume2
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { useToastStore } from "../components/ToastContainer";
import { apiFetch, sendDoseAction } from "../lib/api";
import { cacheTodaySchedule, readCachedTodaySchedule } from "../lib/offlineDb";
import { useAppStore } from "../store/useAppStore";

function slotGroup(timeStr: string): "morning" | "afternoon" | "evening" | "night" {
  const hh = Number((timeStr || "08:00").split(":")[0]);
  if (hh < 12) return "morning";
  if (hh < 17) return "afternoon";
  if (hh < 20) return "evening";
  return "night";
}

function countdownLabel(timeStr: string): string {
  const [hh, mm] = (timeStr || "00:00").split(":").map(Number);
  const now = new Date();
  const target = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hh, mm);
  const diffMins = Math.round((target.getTime() - now.getTime()) / 60000);
  if (diffMins <= 0) return "Due now";
  const h = Math.floor(diffMins / 60);
  const m = diffMins % 60;
  return h > 0 ? `In ${h}h ${m}m` : `In ${m}m`;
}

export default function TodayPage() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activePatientId, elderMode } = useAppStore();

  const [tab, setTab] = useState<"schedule" | "insights">("schedule");
  const [range, setRange] = useState<"7d" | "30d" | "90d">("7d");
  const [skipModalDoseId, setSkipModalDoseId] = useState<number | null>(null);
  const [showRiskInfo, setShowRiskInfo] = useState(false);
  const [chemistPhone, setChemistPhone] = useState(() => localStorage.getItem("ss_chemist_phone") || "");
  const [apptDoctor, setApptDoctor] = useState("");
  const [apptDate, setApptDate] = useState("");

  const { data: patients } = useQuery({
    queryKey: ["patients"],
    queryFn: () => apiFetch<any[]>("/patients")
  });
  const patientId = activePatientId || patients?.[0]?.id;

  const { data: todayData, isLoading, isFetching, refetch } = useQuery({
    queryKey: ["today", patientId],
    enabled: Boolean(patientId),
    queryFn: async () => {
      try {
        const res = await apiFetch(`/patients/${patientId}/today`);
        await cacheTodaySchedule(patientId!, res);
        return res;
      } catch (err) {
        const cached = await readCachedTodaySchedule(patientId!);
        if (cached?.payload) return cached.payload;
        throw err;
      }
    }
  });

  const { data: adherence } = useQuery({
    queryKey: ["adherence", patientId, range],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch(`/patients/${patientId}/adherence?range=${range}`)
  });

  const { data: refills } = useQuery({
    queryKey: ["refills", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/refills`)
  });

  const { data: followups } = useQuery({
    queryKey: ["followups", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/followups`)
  });

  const speakDose = (d: any) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const text =
      i18n.language === "hi"
        ? `${d.time} बजे, ${d.name} ${d.dose} ${d.food || ""}`
        : `At ${d.time}, ${d.name} ${d.dose} ${d.food || ""}`;
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = i18n.language === "hi" ? "hi-IN" : "en-IN";
    window.speechSynthesis.speak(utter);
  };

  const act = async (doseEventId: number, action: "take" | "skip" | "snooze" | "undo", reason = "") => {
    if (action === "take" && typeof navigator !== "undefined" && "vibrate" in navigator) {
      navigator.vibrate?.([80]);
    }
    // Optimistic UI update
    const prev = qc.getQueryData<any>(["today", patientId]);
    if (prev?.doses) {
      const nextStatus =
        action === "take" ? "taken" : action === "skip" ? "skipped" : action === "snooze" ? "snoozed" : "due now";
      qc.setQueryData(["today", patientId], {
        ...prev,
        doses: prev.doses.map((d: any) => (d.dose_event_id === doseEventId ? { ...d, status: nextStatus } : d))
      });
    }
    try {
      const res = await sendDoseAction(doseEventId, action, { reason });
      if (res.offlineQueued) {
        pushToast("Saved offline — will sync automatically when online.", "warning");
      } else if (action === "take") {
        pushToast("Dose marked taken.", "success");
      }
    } catch (err: any) {
      if (prev) qc.setQueryData(["today", patientId], prev);
      pushToast(err.message || t("common.error"), "error");
    }
    setSkipModalDoseId(null);
    qc.invalidateQueries({ queryKey: ["today", patientId] });
    qc.invalidateQueries({ queryKey: ["adherence", patientId] });
  };

  const addAppointment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!patientId || !apptDoctor || !apptDate) return;
    try {
      await apiFetch(`/patients/${patientId}/followups`, {
        method: "POST",
        body: JSON.stringify({ doctor: apptDoctor, due_on: apptDate })
      });
      setApptDoctor("");
      setApptDate("");
      qc.invalidateQueries({ queryKey: ["followups", patientId] });
      pushToast("Follow-up appointment added.", "success");
    } catch (err: any) {
      pushToast(err.message, "error");
    }
  };

  const doses: any[] = todayData?.doses || [];
  const grouped = useMemo(() => {
    const g: Record<"morning" | "afternoon" | "evening" | "night", any[]> = {
      morning: [],
      afternoon: [],
      evening: [],
      night: []
    };
    for (const d of doses) g[slotGroup(d.time)].push(d);
    return g;
  }, [doses]);

  if (isLoading) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label={t("common.loading")}>
        <div className="h-8 w-48 rounded-xl bg-slate-200 dark:bg-slate-800 animate-pulse" />
        <div className="h-36 rounded-2xl bg-slate-200 dark:bg-slate-800 animate-pulse" />
        <div className="h-24 rounded-2xl bg-slate-200 dark:bg-slate-800 animate-pulse" />
        <div className="h-24 rounded-2xl bg-slate-200 dark:bg-slate-800 animate-pulse" />
      </div>
    );
  }

  if (!patientId) {
    return (
      <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-6 text-center">
        <h1 className="text-xl font-bold">{t("today.title")}</h1>
        <p className="mt-2 text-sm text-[var(--ss-muted)]">{t("today.noDoses")}</p>
        <Link
          to="/scan"
          className="mt-4 inline-flex items-center justify-center touch-target rounded-xl bg-teal-700 text-white font-semibold px-5 py-3"
        >
          {t("today.scanFirst")}
        </Link>
      </section>
    );
  }

  const nextDose = doses.find((d) => d.status === "due now" || d.status === "snoozed" || d.status === "upcoming");
  const dueNowCount = doses.filter((d) => d.status === "due now").length;
  const pct = todayData?.adherence_percent ?? 100;
  const ringCircumference = 2 * Math.PI * 24;
  const ringOffset = ringCircumference * (1 - pct / 100);

  return (
    <div className="space-y-5">
      {/* Header + Daily Ring */}
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t("today.title")}</h1>
          {todayData && (
            <p className="text-xs text-[var(--ss-muted)]">
              {todayData.date} · {todayData.timezone}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => refetch()}
            aria-label="Refresh schedule"
            className="touch-target p-2 rounded-xl border border-[var(--ss-border)] text-slate-600 dark:text-slate-300"
          >
            <RefreshCw className={`w-4 h-4 ${isFetching ? "animate-spin" : ""}`} aria-hidden="true" />
          </button>
          <svg className="w-14 h-14 -rotate-90" viewBox="0 0 60 60" aria-label={`Adherence ${pct}%`}>
            <circle cx="30" cy="30" r="24" fill="none" stroke="currentColor" strokeWidth="6" className="text-slate-200 dark:text-slate-700" />
            <circle
              cx="30"
              cy="30"
              r="24"
              fill="none"
              stroke="currentColor"
              strokeWidth="6"
              strokeDasharray={ringCircumference}
              strokeDashoffset={ringOffset}
              strokeLinecap="round"
              className="text-teal-700 dark:text-teal-400"
            />
          </svg>
          <span className="text-sm font-bold">{pct}%</span>
        </div>
      </div>

      {/* Sub-tabs: Today Schedule vs Insights & Refills */}
      {!elderMode && (
        <div className="flex gap-2" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "schedule"}
            onClick={() => setTab("schedule")}
            className={`touch-target flex-1 rounded-xl font-semibold text-sm py-2 ${
              tab === "schedule" ? "bg-teal-700 text-white" : "border border-[var(--ss-border)]"
            }`}
          >
            {t("today.title")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "insights"}
            onClick={() => setTab("insights")}
            className={`touch-target flex-1 rounded-xl font-semibold text-sm py-2 ${
              tab === "insights" ? "bg-teal-700 text-white" : "border border-[var(--ss-border)]"
            }`}
          >
            {t("today.adherence")} &amp; {t("timeline.refillsTab")}
          </button>
        </div>
      )}

      {tab === "schedule" && (
        <>
          {dueNowCount > 0 && (
            <div className="rounded-xl bg-teal-50 dark:bg-teal-950/60 border border-teal-300 dark:border-teal-700 px-4 py-3 text-sm font-semibold text-teal-900 dark:text-teal-100 flex items-center gap-2">
              <BellRing className="w-5 h-5 shrink-0" aria-hidden="true" />
              <span>{dueNowCount} dose(s) due right now</span>
            </div>
          )}

          {/* Next Dose Hero Card */}
          {nextDose && (
            <section className="rounded-2xl bg-teal-700 text-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs uppercase tracking-wider text-teal-100 font-semibold">
                <span>{t("today.nextDose")} · {nextDose.time}</span>
                <span>{countdownLabel(nextDose.time)}</span>
              </div>
              <div className="mt-1.5 text-2xl font-bold">
                {nextDose.name} {nextDose.dose}
              </div>
              {nextDose.food && <p className="text-sm text-teal-100 mt-0.5">{nextDose.food}</p>}
              {nextDose.high_risk && (
                <p className="mt-2 text-xs inline-flex items-center gap-1 bg-amber-300 text-amber-950 px-2.5 py-0.5 rounded-full font-bold">
                  <Sparkles className="w-3.5 h-3.5" /> {t("today.highRiskChip")}
                </p>
              )}
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => act(nextDose.dose_event_id, "take")}
                  className={`${elderMode ? "elder-btn" : "touch-target"} flex-1 rounded-xl bg-white text-teal-900 font-bold px-4 py-3 inline-flex items-center justify-center gap-2`}
                >
                  <Check className="w-5 h-5" aria-hidden="true" />
                  <span>{t("today.taken")}</span>
                </button>
                <button
                  type="button"
                  onClick={() => speakDose(nextDose)}
                  aria-label={t("today.voiceRead")}
                  className="touch-target rounded-xl bg-teal-800 text-white px-4 py-3 inline-flex items-center gap-1.5"
                >
                  <Volume2 className="w-5 h-5" aria-hidden="true" />
                </button>
              </div>
            </section>
          )}

          {/* Grouped Timeline */}
          {doses.length === 0 ? (
            <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-6 text-center">
              <p className="text-sm text-[var(--ss-muted)]">{t("today.noDoses")}</p>
              <Link
                to="/scan"
                className="mt-4 inline-flex touch-target rounded-xl bg-teal-700 text-white font-semibold px-4 py-2.5"
              >
                {t("today.scanFirst")}
              </Link>
            </section>
          ) : (
            (["morning", "afternoon", "evening", "night"] as const).map((slot) => {
              const items = grouped[slot];
              if (items.length === 0) return null;
              return (
                <section key={slot} className="space-y-2.5">
                  <h2 className="text-sm font-bold uppercase tracking-wide text-[var(--ss-muted)]">
                    {t(`today.${slot}`)}
                  </h2>
                  <ul className="space-y-2.5">
                    {items.map((d) => {
                      const StatusIcon =
                        d.status === "taken"
                          ? CheckCircle2
                          : d.status === "missed"
                            ? AlertCircle
                            : d.status === "skipped"
                              ? PauseCircle
                              : Clock;
                      const badgeCls =
                        d.status === "taken"
                          ? "bg-emerald-100 text-emerald-900"
                          : d.status === "missed"
                            ? "bg-rose-100 text-rose-900"
                            : d.status === "skipped"
                              ? "bg-slate-200 text-slate-900"
                              : "bg-amber-100 text-amber-900";
                      return (
                        <li
                          key={d.dose_event_id}
                          className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                        >
                          <div>
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="font-mono font-bold text-teal-800 dark:text-teal-300">
                                {d.time}
                              </span>
                              <span className="font-semibold text-lg">{d.name}</span>
                              <span className="text-sm text-[var(--ss-muted)]">{d.dose}</span>
                            </div>
                            <div className="text-xs text-[var(--ss-muted)] mt-1 flex items-center gap-2 flex-wrap">
                              {d.food && <span>{d.food}</span>}
                              <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-semibold ${badgeCls}`}>
                                <StatusIcon className="w-3.5 h-3.5" aria-hidden="true" />
                                {d.status}
                              </span>
                              {d.high_risk && (
                                <button
                                  type="button"
                                  onClick={() => setShowRiskInfo((v) => !v)}
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-950 font-semibold"
                                >
                                  <HelpCircle className="w-3.5 h-3.5" />
                                  {t("today.highRiskChip")}
                                </button>
                              )}
                            </div>
                          </div>

                          <div className="flex items-center gap-2 flex-wrap">
                            {d.status === "taken" || d.status === "skipped" || d.status === "snoozed" ? (
                              <button
                                type="button"
                                onClick={() => act(d.dose_event_id, "undo")}
                                className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-semibold inline-flex items-center gap-1"
                              >
                                <Undo2 className="w-4 h-4" />
                                <span>{t("today.undo")}</span>
                              </button>
                            ) : (
                              <>
                                <button
                                  type="button"
                                  onClick={() => act(d.dose_event_id, "take")}
                                  className={`${elderMode ? "elder-btn" : "touch-target"} px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1`}
                                >
                                  <Check className="w-4 h-4" />
                                  <span>{t("today.taken")}</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => act(d.dose_event_id, "snooze")}
                                  className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-medium inline-flex items-center gap-1"
                                >
                                  <Clock className="w-4 h-4" />
                                  <span>{t("today.snooze")}</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setSkipModalDoseId(d.dose_event_id)}
                                  className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-medium inline-flex items-center gap-1"
                                >
                                  <SkipForward className="w-4 h-4" />
                                  <span>{t("today.skip")}</span>
                                </button>
                              </>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </section>
              );
            })
          )}

          {showRiskInfo && (
            <div className="rounded-2xl border border-amber-300 bg-amber-50 text-amber-950 p-4 text-sm space-y-1">
              <p className="font-bold">{t("today.howRiskWorks")}</p>
              <p>{t("today.riskExplanation")}</p>
            </div>
          )}

          {skipModalDoseId !== null && (
            <div className="fixed inset-0 z-50 bg-black/50 grid place-items-center p-4">
              <div className="max-w-sm w-full rounded-2xl bg-[var(--ss-surface)] border border-[var(--ss-border)] p-5 space-y-3">
                <p className="font-bold">{t("today.skipReasonPrompt")}</p>
                <div className="grid grid-cols-1 gap-2">
                  {(["side_effect", "ran_out", "doctor_stopped", "other"] as const).map((rk) => (
                    <button
                      key={rk}
                      type="button"
                      onClick={() => act(skipModalDoseId, "skip", t(`today.skipReasons.${rk}`))}
                      className="touch-target rounded-xl border border-[var(--ss-border)] px-4 py-2 text-left font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      {t(`today.skipReasons.${rk}`)}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setSkipModalDoseId(null)}
                  className="w-full touch-target rounded-xl bg-slate-200 dark:bg-slate-700 font-semibold py-2"
                >
                  {t("common.cancel")}
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {tab === "insights" && (
        <div className="space-y-5">
          {/* Streaks & Summary */}
          {adherence && (
            <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-lg font-bold">{t("today.adherence")}</h2>
                <div className="flex gap-1.5">
                  {(["7d", "30d", "90d"] as const).map((r) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => setRange(r)}
                      className={`px-3 py-1 rounded-lg text-xs font-semibold border ${
                        range === r ? "bg-teal-700 text-white border-teal-700" : "border-[var(--ss-border)]"
                      }`}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                  <div className="text-xl font-bold text-teal-700 dark:text-teal-300">
                    {adherence.adherence_percent}%
                  </div>
                  <div className="text-xs text-[var(--ss-muted)]">{t("today.adherence")}</div>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                  <div className="text-xl font-bold inline-flex items-center gap-1">
                    <Flame className="w-4 h-4 text-amber-600" />
                    {adherence.current_streak_days}
                  </div>
                  <div className="text-xs text-[var(--ss-muted)]">{t("today.streak")}</div>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800 p-3">
                  <div className="text-xl font-bold">{adherence.most_missed_slot || "—"}</div>
                  <div className="text-xs text-[var(--ss-muted)]">{t("today.mostMissed")}</div>
                </div>
              </div>

              {/* Weekly Heatmap (last 7 days) */}
              <div>
                <p className="text-xs font-semibold text-[var(--ss-muted)] mb-2">7-day heatmap</p>
                <div className="grid grid-cols-7 gap-1.5">
                  {(adherence.daily || []).slice(-7).map((day: any) => {
                    const cls =
                      day.total === 0
                        ? "bg-slate-100 dark:bg-slate-800"
                        : day.percent >= 100
                          ? "bg-emerald-600 text-white"
                          : day.percent > 0
                            ? "bg-amber-400 text-slate-950"
                            : "bg-rose-500 text-white";
                    return (
                      <div key={day.date} className={`rounded-lg p-2 text-center text-[11px] font-bold ${cls}`}>
                        <div>{day.date.slice(5)}</div>
                        <div>{day.percent}%</div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Trend Chart */}
              {(adherence.daily || []).length > 0 && (
                <div className="h-44 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={adherence.daily}>
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Area type="monotone" dataKey="percent" stroke="#0f766e" fill="#99f6e4" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}

              {/* Per-medicine bars */}
              <div className="space-y-2">
                {(adherence.per_medicine || []).map((pm: any) => (
                  <div key={pm.name} className="text-xs">
                    <div className="flex justify-between font-semibold mb-1">
                      <span>{pm.name}</span>
                      <span>{pm.taken}/{pm.total} ({pm.percent}%)</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                      <div className="h-full bg-teal-700" style={{ width: `${pm.percent}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Refill Tracker + WhatsApp Chemist Message */}
          <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
            <h2 className="text-lg font-bold">{t("timeline.refillsTab")}</h2>
            <input
              type="text"
              placeholder="Chemist WhatsApp number (optional, e.g. 9198...)"
              value={chemistPhone}
              onChange={(e) => {
                setChemistPhone(e.target.value);
                localStorage.setItem("ss_chemist_phone", e.target.value);
              }}
              className="w-full touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
            />
            {(refills || []).length === 0 ? (
              <p className="text-sm text-[var(--ss-muted)]">No medicines running out in the next 3 days.</p>
            ) : (
              (refills || []).map((r) => {
                const msg = encodeURIComponent(
                  `Hello, I need a refill for ${r.name} ${r.dose} (course ends ${r.ends_on}). Thank you.`
                );
                const cleanNum = chemistPhone.replace(/\D/g, "");
                const waUrl = cleanNum ? `https://wa.me/${cleanNum}?text=${msg}` : `https://wa.me/?text=${msg}`;
                return (
                  <div key={r.med_id} className="rounded-xl border border-amber-300 bg-amber-50 text-amber-950 p-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="text-sm">
                      <p className="font-bold">{r.name} {r.dose}</p>
                      <p className="text-xs">
                        {t("timeline.refillEndsIn", { days: r.days_left })} · {t("timeline.pillsLeft", { count: r.pills_remaining_estimate })}
                      </p>
                    </div>
                    <a
                      href={waUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="touch-target px-3 py-2 rounded-xl bg-emerald-700 text-white text-xs font-bold inline-flex items-center gap-1"
                    >
                      <MessageCircle className="w-4 h-4" />
                      {t("timeline.orderRefill")}
                    </a>
                  </div>
                );
              })
            )}
          </section>

          {/* Follow-up Appointments & .ics Export */}
          <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-bold">Follow-up appointments</h2>
              <a
                href={`/api/v1/patients/${patientId}/calendar.ics`}
                className="touch-target px-3 py-1.5 rounded-xl border border-teal-700 text-teal-800 dark:text-teal-200 text-xs font-semibold inline-flex items-center gap-1"
              >
                <Calendar className="w-4 h-4" />
                {t("timeline.calendarIcs")}
              </a>
            </div>
            {(followups || []).map((f) => (
              <div key={f.prescription_id} className="text-sm border-b border-[var(--ss-border)] pb-2">
                <span className="font-semibold">{f.doctor}</span> · {t("timeline.followupDue", { date: f.due_on })} ({f.days_left}d)
              </div>
            ))}
            <form onSubmit={addAppointment} className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
              <input
                type="text"
                required
                placeholder="Doctor / Clinic"
                value={apptDoctor}
                onChange={(e) => setApptDoctor(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <input
                type="date"
                required
                value={apptDate}
                onChange={(e) => setApptDate(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <button
                type="submit"
                className="touch-target rounded-xl bg-teal-700 text-white text-sm font-semibold px-4"
              >
                + Add appointment
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
