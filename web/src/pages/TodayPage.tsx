import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, SkipForward, Undo2, Volume2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { apiFetch, sendDoseAction } from "../lib/api";
import { cacheTodaySchedule, readCachedTodaySchedule } from "../lib/offlineDb";
import { useAppStore } from "../store/useAppStore";

export default function TodayPage() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const { activePatientId, elderMode, addToast } = useAppStore();

  const { data: patients } = useQuery({
    queryKey: ["patients"],
    queryFn: () => apiFetch<any[]>("/api/v1/patients")
  });
  const patientId = activePatientId || patients?.[0]?.id;

  const { data: todayData, isLoading } = useQuery({
    queryKey: ["today", patientId],
    enabled: Boolean(patientId),
    queryFn: async () => {
      try {
        const res = await apiFetch(`/api/v1/patients/${patientId}/today`);
        await cacheTodaySchedule(patientId!, res);
        return res;
      } catch (err) {
        const cached = await readCachedTodaySchedule(patientId!);
        if (cached?.payload) return cached.payload;
        throw err;
      }
    }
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

  const act = async (doseEventId: number, action: "take" | "skip" | "snooze" | "undo") => {
    const res = await sendDoseAction(doseEventId, action);
    if (res.offlineQueued) {
      addToast("Saved offline — will sync automatically when online.", "warn");
    }
    qc.invalidateQueries({ queryKey: ["today", patientId] });
  };

  if (!patientId && !isLoading) {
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

  const doses: any[] = todayData?.doses || [];
  const nextDose = doses.find((d) => d.status === "due now" || d.status === "upcoming" || d.status === "snoozed");

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">{t("today.title")}</h1>
        {todayData && (
          <span className="px-3 py-1 rounded-full bg-teal-100 text-teal-900 dark:bg-teal-950 dark:text-teal-200 text-sm font-bold">
            {t("today.adherence")}: {todayData.adherence_percent}%
          </span>
        )}
      </div>

      {nextDose && (
        <section className="rounded-2xl bg-teal-700 text-white p-5 shadow-sm">
          <div className="text-xs uppercase tracking-wider text-teal-100 font-semibold">
            {t("today.nextDose")} · {nextDose.time}
          </div>
          <div className="mt-1 text-2xl font-bold">{nextDose.name} {nextDose.dose}</div>
          {nextDose.food && <p className="text-sm text-teal-100 mt-0.5">{nextDose.food}</p>}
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
        <ul className="space-y-3">
          {doses.map((d) => (
            <li
              key={d.dose_event_id}
              className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono font-bold text-teal-800 dark:text-teal-300">{d.time}</span>
                  <span className="font-semibold text-lg">{d.name}</span>
                  <span className="text-sm text-[var(--ss-muted)]">{d.dose}</span>
                </div>
                <div className="text-xs text-[var(--ss-muted)] mt-1 flex items-center gap-2 flex-wrap">
                  <span>{d.food}</span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 font-semibold">
                    {d.status}
                  </span>
                  {d.high_risk && (
                    <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 font-semibold">
                      {t("today.highRiskChip")}
                    </span>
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
                    <Undo2 className="w-4 h-4" aria-hidden="true" />
                    <span>{t("today.undo")}</span>
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => act(d.dose_event_id, "take")}
                      className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1"
                    >
                      <Check className="w-4 h-4" aria-hidden="true" />
                      <span>{t("today.taken")}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => act(d.dose_event_id, "snooze")}
                      className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-medium inline-flex items-center gap-1"
                    >
                      <Clock className="w-4 h-4" aria-hidden="true" />
                      <span>{t("today.snooze")}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => act(d.dose_event_id, "skip")}
                      className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-medium inline-flex items-center gap-1"
                    >
                      <SkipForward className="w-4 h-4" aria-hidden="true" />
                      <span>{t("today.skip")}</span>
                    </button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
