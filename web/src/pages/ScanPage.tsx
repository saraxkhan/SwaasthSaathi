import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Crop,
  Plus,
  RefreshCw,
  RotateCw,
  Sparkles,
  Trash2,
  Upload,
  ZoomIn
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { CameraCapture } from "../components/CameraCapture";
import { useToastStore } from "../components/ToastContainer";
import { apiFetch } from "../lib/api";
import { PreparedImage, prepareScanImage } from "../lib/imagePrep";
import { useAppStore } from "../store/useAppStore";

interface DraftMedicine {
  name: string;
  generic_name?: string | null;
  dose: string;
  form: string;
  times: string[];
  food: string;
  duration_days: number | null;
  notes: string;
  confidence: number | null;
  needs_check: boolean;
  known: boolean;
  line: string;
}

const PRESET_SLOTS = [
  { label: "Morning", time: "08:00" },
  { label: "Afternoon", time: "14:00" },
  { label: "Evening", time: "20:00" },
  { label: "Night", time: "21:00" }
];

export default function ScanPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const activePatientId = useAppStore((s) => s.activePatientId);

  const { data: patients } = useQuery({
    queryKey: ["patients"],
    queryFn: () => apiFetch<any[]>("/patients")
  });
  const patientId = activePatientId || patients?.[0]?.id;

  const { data: catalogSample } = useQuery({
    queryKey: ["med-catalog"],
    queryFn: () => apiFetch<Array<{ generic: string; brands: string[] }>>("/medicines/catalog")
  });

  const [cameraOpen, setCameraOpen] = useState(false);
  const [rawFile, setRawFile] = useState<File | null>(null);
  const [rotateDeg, setRotateDeg] = useState(0);
  const [contrastBoost, setContrastBoost] = useState(true);
  const [cropMarginPct, setCropMarginPct] = useState(0);
  const [prepared, setPrepared] = useState<PreparedImage | null>(null);

  const [mode, setMode] = useState<"auto" | "rules" | "hybrid" | "ner">("auto");
  const [aiConsent, setAiConsent] = useState(false);
  const [uploading, setUploading] = useState(false);

  const [scanJob, setScanJob] = useState<any | null>(null);
  const [doctor, setDoctor] = useState("");
  const [rxDate, setRxDate] = useState("");
  const [followupDays, setFollowupDays] = useState<string>("");
  const [keepImage, setKeepImage] = useState(false);
  const [medicines, setMedicines] = useState<DraftMedicine[]>([]);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [zoom, setZoom] = useState(1);
  const [customTimeInput, setCustomTimeInput] = useState("18:00");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!rawFile) return;
    let url = "";
    prepareScanImage(rawFile, { rotateDeg, contrastBoost, cropMarginPct })
      .then((res) => {
        url = res.previewUrl;
        setPrepared(res);
      })
      .catch(() => undefined);
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [rawFile, rotateDeg, contrastBoost, cropMarginPct]);

  const loadJobIntoDraft = (job: any) => {
    setScanJob(job);
    setDoctor(job.doctor || "");
    setRxDate(job.rx_date || "");
    setFollowupDays(job.followup_days ? String(job.followup_days) : "");
    setMedicines(job.medicines || []);
    setSelectedIdx(job.medicines?.length ? 0 : null);
  };

  const handleUploadAndScan = async () => {
    if (!patientId) {
      pushToast("Create a patient profile in Me tab first.", "warning");
      return;
    }
    const blob = prepared?.blob || rawFile;
    if (!blob) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("patient_id", String(patientId));
      fd.append("mode", mode);
      fd.append("ai_consent", String(aiConsent));
      fd.append("file", blob, rawFile?.name || "prescription.png");
      const job = await apiFetch("/scans", { method: "POST", body: fd });
      loadJobIntoDraft(job);
      pushToast(`Extracted ${job.medicines?.length || 0} medicine(s). Please review.`, "success");
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    } finally {
      setUploading(false);
    }
  };

  const handleReparse = async (newMode: "rules" | "hybrid" | "ner") => {
    if (!scanJob) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("mode", newMode);
      const job = await apiFetch(`/scans/${scanJob.id}/reparse`, { method: "POST", body: fd });
      loadJobIntoDraft(job);
      setMode(newMode);
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    } finally {
      setUploading(false);
    }
  };

  const updateMed = (idx: number, patch: Partial<DraftMedicine>) => {
    setMedicines((prev) => prev.map((m, i) => (i === idx ? { ...m, ...patch } : m)));
  };

  const toggleTime = (idx: number, tm: string) => {
    const cur = medicines[idx]?.times || [];
    const next = cur.includes(tm) ? cur.filter((x) => x !== tm) : [...cur, tm].sort();
    updateMed(idx, { times: next });
  };

  const addEmptyMedicine = () => {
    setMedicines((prev) => [
      ...prev,
      {
        name: "",
        dose: "",
        form: "Tab",
        times: ["08:00"],
        food: "after food",
        duration_days: 15,
        notes: "",
        confidence: null,
        needs_check: true,
        known: false,
        line: ""
      }
    ]);
    setSelectedIdx(medicines.length);
  };

  const handleConfirmSave = async () => {
    if (!scanJob) return;
    const valid = medicines.filter((m) => m.name.trim());
    if (valid.length === 0) {
      pushToast("Add at least one medicine before saving.", "warning");
      return;
    }
    setSaving(true);
    try {
      await apiFetch(`/scans/${scanJob.id}/confirm`, {
        method: "POST",
        body: JSON.stringify({
          doctor,
          rx_date: rxDate,
          followup_days: followupDays ? Number(followupDays) : null,
          keep_image: keepImage,
          medicines: valid
        })
      });
      qc.invalidateQueries({ queryKey: ["today", patientId] });
      qc.invalidateQueries({ queryKey: ["prescriptions", patientId] });
      pushToast("Schedule saved!", "success");
      nav("/today");
    } catch (err: any) {
      pushToast(err.message || t("common.error"), "error");
    } finally {
      setSaving(false);
    }
  };

  const selectedMed = selectedIdx !== null ? medicines[selectedIdx] : null;
  const activeTokens = selectedMed?.name
    ? selectedMed.name
        .toLowerCase()
        .split(/\s+/)
        .filter((w) => w.length >= 3)
    : [];

  return (
    <div
      className="space-y-5"
      onPaste={(e) => {
        const f = e.clipboardData?.files?.[0];
        if (f && f.type.startsWith("image/")) setRawFile(f);
      }}
    >
      <h1 className="text-2xl font-bold">{t("scan.title")}</h1>

      {cameraOpen && (
        <CameraCapture
          onCapture={(file) => {
            setRawFile(file);
            setScanJob(null);
            setCameraOpen(false);
          }}
          onClose={() => setCameraOpen(false)}
        />
      )}

      {/* Upload / Camera Dropzone */}
      {!scanJob && (
        <section
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const f = e.dataTransfer.files?.[0];
            if (f) {
              setRawFile(f);
              setScanJob(null);
            }
          }}
          className="rounded-2xl border-2 border-dashed border-teal-400 dark:border-teal-700 bg-[var(--ss-surface)] p-5 space-y-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setCameraOpen(true)}
              className="touch-target rounded-xl bg-teal-700 text-white font-semibold px-4 py-3 flex items-center justify-center gap-2"
            >
              <Camera className="w-5 h-5" aria-hidden="true" />
              <span>{t("scan.camera")}</span>
            </button>
            <label className="touch-target rounded-xl border border-teal-700 text-teal-800 dark:text-teal-200 font-semibold px-4 py-3 flex items-center justify-center gap-2 cursor-pointer">
              <Upload className="w-5 h-5" aria-hidden="true" />
              <span>{t("scan.upload")}</span>
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    setRawFile(f);
                    setScanJob(null);
                  }
                }}
              />
            </label>
          </div>

          {prepared && (
            <div className="space-y-3 pt-2">
              {prepared.isBlurryOrDark && (
                <div className="rounded-xl bg-amber-50 border border-amber-300 text-amber-950 p-3 text-sm flex items-start gap-2">
                  <AlertTriangle className="w-5 h-5 shrink-0 text-amber-700" aria-hidden="true" />
                  <span>{t("scan.blurWarning")}</span>
                </div>
              )}
              <img
                src={prepared.previewUrl}
                alt="Prepared prescription preview"
                className="max-h-72 mx-auto rounded-xl border border-[var(--ss-border)]"
              />
              <div className="flex flex-wrap items-center gap-2 justify-center text-xs">
                <button
                  type="button"
                  onClick={() => setRotateDeg((r) => (r + 90) % 360)}
                  className="touch-target px-3 py-1.5 rounded-lg border border-[var(--ss-border)] inline-flex items-center gap-1"
                >
                  <RotateCw className="w-4 h-4" /> Rotate 90°
                </button>
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--ss-border)]">
                  <input
                    type="checkbox"
                    checked={contrastBoost}
                    onChange={(e) => setContrastBoost(e.target.checked)}
                    className="accent-teal-700"
                  />
                  Contrast boost
                </label>
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[var(--ss-border)]">
                  <Crop className="w-4 h-4" />
                  Trim {cropMarginPct}%
                  <input
                    type="range"
                    min={0}
                    max={30}
                    step={5}
                    value={cropMarginPct}
                    onChange={(e) => setCropMarginPct(Number(e.target.value))}
                  />
                </label>
              </div>
            </div>
          )}

          <details className="text-sm pt-1">
            <summary className="cursor-pointer font-semibold text-teal-800 dark:text-teal-300">
              {t("scan.advancedMode")} ({mode})
            </summary>
            <div className="mt-2 space-y-2">
              <div className="flex flex-wrap gap-2">
                {(["auto", "rules", "hybrid", "ner"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMode(m)}
                    className={`px-3 py-1.5 rounded-lg border text-xs font-semibold ${
                      mode === m ? "bg-teal-700 text-white border-teal-700" : "border-[var(--ss-border)]"
                    }`}
                  >
                    {m.toUpperCase()}
                  </button>
                ))}
              </div>
              <label className="flex items-start gap-2 text-xs text-[var(--ss-muted)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={aiConsent}
                  onChange={(e) => setAiConsent(e.target.checked)}
                  className="mt-0.5 accent-teal-700"
                />
                <span>{t("scan.aiFallbackConsent")}</span>
              </label>
            </div>
          </details>

          {rawFile && (
            <button
              type="button"
              onClick={handleUploadAndScan}
              disabled={uploading}
              className="w-full touch-target rounded-xl bg-teal-700 hover:bg-teal-800 text-white font-bold py-3"
            >
              {uploading ? t("common.loading") : t("scan.title")}
            </button>
          )}
        </section>
      )}

      {/* Side-by-side Human-in-the-loop Review Screen */}
      {scanJob && (
        <div className="space-y-4">
          <div className="rounded-xl bg-amber-50 border border-amber-300 text-amber-950 p-3.5 text-sm flex items-start gap-2">
            <AlertTriangle className="w-5 h-5 shrink-0 text-amber-700 mt-0.5" aria-hidden="true" />
            <div>
              <p className="font-semibold">{t("scan.handwritingBanner")}</p>
              {scanJob.ai_suggested && (
                <span className="mt-1 inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-purple-100 text-purple-900 text-xs font-bold">
                  <Sparkles className="w-3.5 h-3.5" /> {t("scan.aiSuggestedBadge")}
                </span>
              )}
            </div>
          </div>

          {scanJob.duplicate_warnings?.map((w: string, i: number) => (
            <div key={i} className="rounded-xl bg-sky-50 border border-sky-300 text-sky-950 p-3 text-sm">
              {w}
            </div>
          ))}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
            {/* Image + OCR token box highlight viewer */}
            <div className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-3 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold">Prescription image</span>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => setZoom((z) => (z >= 2 ? 1 : z + 0.5))}
                    className="px-2 py-1 rounded border border-[var(--ss-border)] inline-flex items-center gap-1"
                  >
                    <ZoomIn className="w-3.5 h-3.5" /> {zoom}x
                  </button>
                  <button
                    type="button"
                    onClick={() => handleReparse(scanJob.mode === "rules" ? "ner" : "rules")}
                    className="px-2 py-1 rounded border border-[var(--ss-border)] inline-flex items-center gap-1"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Re-parse
                  </button>
                </div>
              </div>
              <div className="overflow-auto max-h-[420px] border rounded-xl relative">
                <div className="relative inline-block" style={{ transform: `scale(${zoom})`, transformOrigin: "top left" }}>
                  <img
                    src={prepared?.previewUrl || `/api/v1/scans/${scanJob.id}/image`}
                    alt="Scanned prescription"
                    className="block max-w-full"
                  />
                  {(scanJob.word_boxes || []).map((box: any, i: number) => {
                    const hit = activeTokens.some((tok) => box.text.toLowerCase().includes(tok));
                    if (!hit) return null;
                    return (
                      <div
                        key={i}
                        style={{
                          left: `${box.x * 100}%`,
                          top: `${box.y * 100}%`,
                          width: `${box.w * 100}%`,
                          height: `${box.h * 100}%`
                        }}
                        className="absolute border-2 border-teal-500 bg-teal-400/25 pointer-events-none"
                      />
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Editable Medicine Cards */}
            <div className="space-y-3">
              <div className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-4 grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <div>
                  <label className="block text-xs font-semibold mb-1">{t("scan.doctor")}</label>
                  <input
                    type="text"
                    value={doctor}
                    onChange={(e) => setDoctor(e.target.value)}
                    className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">{t("scan.rxDate")}</label>
                  <input
                    type="text"
                    value={rxDate}
                    onChange={(e) => setRxDate(e.target.value)}
                    placeholder="YYYY-MM-DD"
                    className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">{t("scan.followupDays")}</label>
                  <input
                    type="number"
                    value={followupDays}
                    onChange={(e) => setFollowupDays(e.target.value)}
                    className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm"
                  />
                </div>
              </div>

              <datalist id="ss-med-catalog">
                {(catalogSample || []).map((c) => (
                  <option key={c.generic} value={c.generic} />
                ))}
              </datalist>

              {medicines.map((m, idx) => (
                <div
                  key={idx}
                  onClick={() => setSelectedIdx(idx)}
                  className={`rounded-2xl border p-4 space-y-3 bg-[var(--ss-surface)] ${
                    selectedIdx === idx
                      ? "border-teal-600 ring-2 ring-teal-500/20"
                      : "border-[var(--ss-border)]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      {m.needs_check && (
                        <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-950 text-xs font-bold">
                          ⚠ {t("scan.needsCheckBadge")}
                        </span>
                      )}
                      {m.generic_name && m.generic_name.toLowerCase() !== m.name.toLowerCase() && (
                        <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-900 text-xs font-medium">
                          Generic: {m.generic_name}
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setMedicines((prev) => prev.filter((_, i) => i !== idx));
                      }}
                      className="text-xs text-rose-700 inline-flex items-center gap-1 px-2 py-1"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> {t("scan.removeRow")}
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-semibold mb-1">{t("scan.medicineName")}</label>
                      <input
                        list="ss-med-catalog"
                        value={m.name}
                        onChange={(e) => updateMed(idx, { name: e.target.value })}
                        className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm font-semibold"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold mb-1">{t("scan.dose")}</label>
                      <input
                        value={m.dose}
                        onChange={(e) => updateMed(idx, { dose: e.target.value })}
                        className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm"
                      />
                    </div>
                  </div>

                  <div>
                    <span className="block text-xs font-semibold mb-1">{t("scan.times")}</span>
                    <div className="flex flex-wrap gap-1.5 items-center">
                      {PRESET_SLOTS.map((slot) => {
                        const active = m.times.includes(slot.time);
                        return (
                          <button
                            key={slot.time}
                            type="button"
                            onClick={() => toggleTime(idx, slot.time)}
                            className={`px-2.5 py-1 rounded-lg border text-xs font-semibold ${
                              active
                                ? "bg-teal-700 text-white border-teal-700"
                                : "border-[var(--ss-border)]"
                            }`}
                          >
                            {slot.label} ({slot.time})
                          </button>
                        );
                      })}
                      <input
                        type="time"
                        value={customTimeInput}
                        onChange={(e) => setCustomTimeInput(e.target.value)}
                        className="px-2 py-1 rounded border border-[var(--ss-border)] text-xs bg-transparent"
                      />
                      <button
                        type="button"
                        onClick={() => toggleTime(idx, customTimeInput)}
                        className="px-2 py-1 rounded border border-teal-700 text-teal-800 text-xs font-semibold"
                      >
                        + {customTimeInput}
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-xs font-semibold mb-1">{t("scan.food")}</label>
                      <select
                        value={m.food}
                        onChange={(e) => updateMed(idx, { food: e.target.value })}
                        className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-[var(--ss-surface)] px-2 text-sm"
                      >
                        <option value="">Anytime</option>
                        <option value="after food">After food</option>
                        <option value="before food">Before food</option>
                        <option value="with food">With food</option>
                        <option value="empty stomach">Empty stomach</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold mb-1">{t("scan.durationDays")}</label>
                      <input
                        type="number"
                        min={1}
                        max={365}
                        value={m.duration_days ?? ""}
                        onChange={(e) =>
                          updateMed(idx, { duration_days: e.target.value ? Number(e.target.value) : null })
                        }
                        className="w-full touch-target rounded-lg border border-[var(--ss-border)] bg-transparent px-2.5 text-sm"
                      />
                    </div>
                  </div>
                </div>
              ))}

              <button
                type="button"
                onClick={addEmptyMedicine}
                className="touch-target w-full rounded-xl border border-dashed border-teal-600 text-teal-800 dark:text-teal-300 font-semibold py-2.5 inline-flex items-center justify-center gap-1.5"
              >
                <Plus className="w-4 h-4" /> {t("scan.addRow")}
              </button>

              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <input
                  type="checkbox"
                  checked={keepImage}
                  onChange={(e) => setKeepImage(e.target.checked)}
                  className="w-4 h-4 accent-teal-700"
                />
                <span>{t("scan.keepImage")}</span>
              </label>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setScanJob(null);
                    setRawFile(null);
                    setPrepared(null);
                  }}
                  className="touch-target px-4 py-3 rounded-xl border border-[var(--ss-border)] font-semibold"
                >
                  {t("scan.retake")}
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleConfirmSave}
                  className="flex-1 touch-target rounded-xl bg-teal-700 hover:bg-teal-800 text-white font-bold py-3 inline-flex items-center justify-center gap-2"
                >
                  <CheckCircle2 className="w-5 h-5" /> {t("scan.confirmSave")}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
