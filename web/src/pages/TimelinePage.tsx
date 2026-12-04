import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Download,
  FileText,
  FolderOpen,
  HeartPulse,
  Pause,
  Play,
  Trash2,
  Upload
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { useToastStore } from "../components/ToastContainer";
import { apiFetch } from "../lib/api";
import { useAppStore } from "../store/useAppStore";

export default function TimelinePage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const activePatientId = useAppStore((s) => s.activePatientId);

  const { data: patients } = useQuery({
    queryKey: ["patients"],
    queryFn: () => apiFetch<any[]>("/patients")
  });
  const patientId = activePatientId || patients?.[0]?.id;

  const [subTab, setSubTab] = useState<"rx" | "vitals" | "vault">("rx");
  const [vitalType, setVitalType] = useState<"bp" | "blood_sugar" | "weight" | "spo2">("bp");
  const [val1, setVal1] = useState("");
  const [val2, setVal2] = useState("");
  const [context, setContext] = useState("fasting");
  const [targetMin, setTargetMin] = useState("");
  const [targetMax, setTargetMax] = useState("");
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("lab_report");
  const [docFile, setDocFile] = useState<File | null>(null);

  const { data: prescriptions } = useQuery({
    queryKey: ["prescriptions", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/prescriptions`)
  });

  const { data: dupNotice } = useQuery({
    queryKey: ["duplicates", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<{ warnings: string[] }>(`/patients/${patientId}/duplicates`)
  });

  const { data: vitalsData } = useQuery({
    queryKey: ["vitals", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<{ disclaimer: string; items: any[] }>(`/patients/${patientId}/vitals`)
  });

  const { data: docs } = useQuery({
    queryKey: ["documents", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/documents`)
  });

  if (!patientId) {
    return (
      <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-6 text-center">
        <h1 className="text-xl font-bold">{t("timeline.title")}</h1>
        <p className="mt-2 text-sm text-[var(--ss-muted)]">{t("timeline.noPrescriptions")}</p>
        <Link
          to="/scan"
          className="mt-4 inline-flex touch-target rounded-xl bg-teal-700 text-white font-semibold px-4 py-2.5"
        >
          {t("nav.scan")}
        </Link>
      </section>
    );
  }

  const unitFor = (vt: string) =>
    vt === "bp" ? "mmHg" : vt === "blood_sugar" ? "mg/dL" : vt === "weight" ? "kg" : "%";

  const addVital = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!val1) return;
    try {
      await apiFetch(`/patients/${patientId}/vitals`, {
        method: "POST",
        body: JSON.stringify({
          vital_type: vitalType,
          value_primary: Number(val1),
          value_secondary: vitalType === "bp" && val2 ? Number(val2) : null,
          unit: unitFor(vitalType),
          context,
          target_min: targetMin ? Number(targetMin) : null,
          target_max: targetMax ? Number(targetMax) : null
        })
      });
      setVal1("");
      setVal2("");
      qc.invalidateQueries({ queryKey: ["vitals", patientId] });
      pushToast("Vital recorded.", "success");
    } catch (err: any) {
      pushToast(err.message, "error");
    }
  };

  const uploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docFile || !docTitle.trim()) return;
    const fd = new FormData();
    fd.append("title", docTitle.trim());
    fd.append("doc_type", docType);
    fd.append("file", docFile);
    try {
      await apiFetch(`/patients/${patientId}/documents`, { method: "POST", body: fd });
      setDocTitle("");
      setDocFile(null);
      qc.invalidateQueries({ queryKey: ["documents", patientId] });
      pushToast("Document saved to vault.", "success");
    } catch (err: any) {
      pushToast(err.message, "error");
    }
  };

  const chartSeries = (vitalsData?.items || [])
    .filter((v) => v.vital_type === vitalType)
    .slice(0, 20)
    .reverse()
    .map((v) => ({
      date: v.recorded_at.slice(0, 10),
      val: v.value_primary,
      val2: v.value_secondary
    }));
  const latestWithTarget = (vitalsData?.items || []).find(
    (v) => v.vital_type === vitalType && (v.target_min !== null || v.target_max !== null)
  );

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h1 className="text-2xl font-bold">{t("timeline.title")}</h1>
        <div className="flex flex-wrap gap-2">
          <a
            href={`/api/v1/patients/${patientId}/export?format=pdf`}
            className="touch-target px-3 py-2 rounded-xl bg-teal-700 text-white text-xs font-semibold inline-flex items-center gap-1"
          >
            <Download className="w-4 h-4" /> {t("timeline.downloadPdf")}
          </a>
          <a
            href={`/api/v1/patients/${patientId}/export?format=csv`}
            className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-xs font-semibold inline-flex items-center gap-1"
          >
            {t("timeline.downloadCsv")}
          </a>
          <a
            href={`/api/v1/patients/${patientId}/export?format=json`}
            className="touch-target px-3 py-2 rounded-xl border border-[var(--ss-border)] text-xs font-semibold inline-flex items-center gap-1"
          >
            {t("timeline.downloadJson")}
          </a>
        </div>
      </div>

      {/* Sub-navigation tabs */}
      <div className="flex gap-2" role="tablist">
        {(
          [
            { id: "rx", label: t("timeline.prescriptionsTab"), icon: FileText },
            { id: "vitals", label: t("timeline.vitalsTab"), icon: HeartPulse },
            { id: "vault", label: t("timeline.vaultTab"), icon: FolderOpen }
          ] as const
        ).map((tb) => {
          const Icon = tb.icon;
          return (
            <button
              key={tb.id}
              type="button"
              role="tab"
              aria-selected={subTab === tb.id}
              onClick={() => setSubTab(tb.id)}
              className={`touch-target flex-1 rounded-xl text-xs sm:text-sm font-semibold py-2 px-2 inline-flex items-center justify-center gap-1.5 ${
                subTab === tb.id ? "bg-teal-700 text-white" : "border border-[var(--ss-border)]"
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tb.label}</span>
            </button>
          );
        })}
      </div>

      {/* Prescriptions Tab */}
      {subTab === "rx" && (
        <div className="space-y-4">
          {(dupNotice?.warnings || []).map((w, i) => (
            <div key={i} className="rounded-xl bg-amber-50 border border-amber-300 text-amber-950 p-3 text-sm flex items-start gap-2">
              <AlertTriangle className="w-5 h-5 shrink-0 text-amber-700" />
              <span>{w}</span>
            </div>
          ))}

          {!prescriptions || prescriptions.length === 0 ? (
            <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-6 text-center">
              <p className="text-sm text-[var(--ss-muted)]">{t("timeline.noPrescriptions")}</p>
              <Link
                to="/scan"
                className="mt-4 inline-flex touch-target rounded-xl bg-teal-700 text-white font-semibold px-4 py-2.5"
              >
                {t("nav.scan")}
              </Link>
            </section>
          ) : (
            prescriptions.map((rx) => (
              <section
                key={rx.id}
                className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 space-y-3"
              >
                <div className="flex justify-between items-center text-sm">
                  <span className="font-bold">
                    {rx.rx_date} — {rx.doctor || "Doctor"}
                  </span>
                  <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800">
                    {rx.extraction_mode}
                  </span>
                </div>
                <ul className="space-y-2 text-sm">
                  {rx.medicines.map((m: any) => (
                    <li
                      key={m.id}
                      className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--ss-border)] pt-2"
                    >
                      <div>
                        <span className="font-semibold">{m.name}</span>{" "}
                        <span className="text-[var(--ss-muted)]">{m.dose}</span>
                        <p className="text-xs text-[var(--ss-muted)]">
                          {(m.times || []).join(", ")} · {m.food || "anytime"} · {m.duration_days || "—"} days
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          await apiFetch(`/medicines/${m.id}`, {
                            method: "PATCH",
                            body: JSON.stringify({ paused: !m.paused })
                          });
                          qc.invalidateQueries({ queryKey: ["prescriptions", patientId] });
                          qc.invalidateQueries({ queryKey: ["today", patientId] });
                        }}
                        className="touch-target px-3 py-1 rounded-lg border border-[var(--ss-border)] text-xs font-semibold inline-flex items-center gap-1"
                      >
                        {m.paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                        {m.paused ? "Resume" : "Pause"}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))
          )}
        </div>
      )}

      {/* Vitals Log Tab */}
      {subTab === "vitals" && (
        <div className="space-y-4">
          <div className="rounded-xl bg-sky-50 border border-sky-200 text-sky-950 p-3 text-xs">
            {t("timeline.vitalsDisclaimer")}
          </div>

          <form
            onSubmit={addVital}
            className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 space-y-3"
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <select
                value={vitalType}
                onChange={(e) => setVitalType(e.target.value as any)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] px-2 text-sm"
              >
                <option value="bp">Blood pressure (mmHg)</option>
                <option value="blood_sugar">Blood sugar (mg/dL)</option>
                <option value="weight">Weight (kg)</option>
                <option value="spo2">SpO₂ (%)</option>
              </select>
              <input
                type="number"
                step="0.1"
                required
                placeholder={vitalType === "bp" ? "Systolic (e.g. 120)" : `Value (${unitFor(vitalType)})`}
                value={val1}
                onChange={(e) => setVal1(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              {vitalType === "bp" && (
                <input
                  type="number"
                  step="0.1"
                  placeholder="Diastolic (e.g. 80)"
                  value={val2}
                  onChange={(e) => setVal2(e.target.value)}
                  className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
                />
              )}
              <select
                value={context}
                onChange={(e) => setContext(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] px-2 text-sm"
              >
                <option value="resting">Resting</option>
                <option value="fasting">Fasting</option>
                <option value="post_meal">Post-meal</option>
              </select>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <input
                type="number"
                step="0.1"
                placeholder="Doctor target min (optional)"
                value={targetMin}
                onChange={(e) => setTargetMin(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-xs"
              />
              <input
                type="number"
                step="0.1"
                placeholder="Doctor target max (optional)"
                value={targetMax}
                onChange={(e) => setTargetMax(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-xs"
              />
              <button type="submit" className="touch-target rounded-xl bg-teal-700 text-white text-sm font-semibold px-4">
                {t("timeline.addVital")}
              </button>
            </div>
          </form>

          {chartSeries.length > 0 && (
            <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4">
              <div className="flex justify-between items-center mb-2">
                <h2 className="text-sm font-bold uppercase">{vitalType} trend</h2>
                <a
                  href={`/api/v1/patients/${patientId}/vitals/export.csv`}
                  className="text-xs font-semibold text-teal-800 underline"
                >
                  {t("timeline.downloadCsv")}
                </a>
              </div>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartSeries}>
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    {latestWithTarget?.target_min != null && (
                      <ReferenceLine y={latestWithTarget.target_min} stroke="#64748b" strokeDasharray="3 3" />
                    )}
                    {latestWithTarget?.target_max != null && (
                      <ReferenceLine y={latestWithTarget.target_max} stroke="#64748b" strokeDasharray="3 3" />
                    )}
                    <Line type="monotone" dataKey="val" stroke="#0f766e" strokeWidth={2} />
                    {vitalType === "bp" && <Line type="monotone" dataKey="val2" stroke="#0284c7" strokeWidth={2} />}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          <ul className="space-y-2">
            {(vitalsData?.items || []).map((v) => (
              <li
                key={v.id}
                className="rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-3 flex justify-between items-center text-sm"
              >
                <div>
                  <span className="font-bold">{v.vital_type}:</span>{" "}
                  <span>
                    {v.value_primary}
                    {v.value_secondary !== null ? `/${v.value_secondary}` : ""} {v.unit}
                  </span>{" "}
                  <span className="text-xs text-[var(--ss-muted)]">({v.context}) · {v.recorded_at.slice(0, 16).replace("T", " ")}</span>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await apiFetch(`/vitals/${v.id}`, { method: "DELETE" });
                    qc.invalidateQueries({ queryKey: ["vitals", patientId] });
                  }}
                  aria-label="Delete vital"
                  className="text-rose-700 p-1"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Document Vault Tab */}
      {subTab === "vault" && (
        <div className="space-y-4">
          <form
            onSubmit={uploadDoc}
            className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 space-y-3"
          >
            <h2 className="font-bold text-sm">{t("timeline.uploadDoc")}</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                required
                placeholder="Document title (e.g. HbA1c Lab Report)"
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] px-2 text-sm"
              >
                <option value="lab_report">Lab report</option>
                <option value="discharge_summary">Discharge summary</option>
                <option value="other">Other</option>
              </select>
              <input
                type="file"
                accept="image/png,image/jpeg,application/pdf"
                required
                onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                className="text-xs"
              />
            </div>
            <button
              type="submit"
              className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <Upload className="w-4 h-4" /> Save document
            </button>
          </form>

          <ul className="space-y-2">
            {(docs || []).map((d) => (
              <li
                key={d.id}
                className="rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-3 flex justify-between items-center text-sm"
              >
                <div>
                  <p className="font-semibold">{d.title}</p>
                  <p className="text-xs text-[var(--ss-muted)]">{d.doc_type} · {d.uploaded_at.slice(0, 10)}</p>
                </div>
                <div className="flex gap-2">
                  <a
                    href={`/api/v1/documents/${d.id}/file`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="touch-target px-3 py-1.5 rounded-lg border border-[var(--ss-border)] text-xs font-semibold"
                  >
                    Open
                  </a>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch(`/documents/${d.id}`, { method: "DELETE" });
                      qc.invalidateQueries({ queryKey: ["documents", patientId] });
                    }}
                    className="text-rose-700 p-1.5"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
