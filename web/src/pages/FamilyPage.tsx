import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Copy,
  EyeOff,
  HeartPulse,
  MessageCircle,
  QrCode,
  Share2,
  ShieldAlert,
  UserPlus,
  UserX
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useToastStore } from "../components/ToastContainer";
import { apiFetch } from "../lib/api";
import { useAppStore } from "../store/useAppStore";

export default function FamilyPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const pushToast = useToastStore((s) => s.push);
  const { activePatientId, setActivePatientId } = useAppStore();

  const { data: overview } = useQuery({
    queryKey: ["caregiver-overview"],
    queryFn: () => apiFetch<any[]>("/caregiver/patients")
  });

  const patientId = activePatientId || overview?.[0]?.patient_id;
  const activeEntry = overview?.find((x) => x.patient_id === patientId) || overview?.[0];
  const isOwner = activeEntry?.role === "owner";

  const { data: invites } = useQuery({
    queryKey: ["invites", patientId],
    enabled: Boolean(patientId && isOwner),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/invites`)
  });

  const { data: caregivers } = useQuery({
    queryKey: ["caregivers", patientId],
    enabled: Boolean(patientId && isOwner),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/caregivers`)
  });

  const { data: activity } = useQuery({
    queryKey: ["activity", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any[]>(`/patients/${patientId}/activity`)
  });

  const { data: card } = useQuery({
    queryKey: ["emergency-card", patientId],
    enabled: Boolean(patientId),
    queryFn: () => apiFetch<any>(`/patients/${patientId}/emergency-card`)
  });

  const [latestInvite, setLatestInvite] = useState<any | null>(null);
  const [inviteRole, setInviteRole] = useState<"caregiver" | "viewer">("caregiver");
  const [legacyCode, setLegacyCode] = useState("");
  const [nudgeMsg, setNudgeMsg] = useState("");
  const [lockScreenCard, setLockScreenCard] = useState(false);

  const [bloodGroup, setBloodGroup] = useState("");
  const [allergies, setAllergies] = useState("");
  const [contacts, setContacts] = useState("");
  const [cardNotes, setCardNotes] = useState("");

  useEffect(() => {
    if (card) {
      setBloodGroup(card.blood_group || "");
      setAllergies(card.allergies || "");
      setContacts(card.emergency_contacts || "");
      setCardNotes(card.notes || "");
    }
  }, [card]);

  const createInvite = async () => {
    if (!patientId) return;
    const res = await apiFetch(`/patients/${patientId}/invites`, {
      method: "POST",
      body: JSON.stringify({ role: inviteRole, expires_hours: 24 })
    });
    const fullUrl = `${window.location.origin}${res.invite_path}`;
    setLatestInvite({ ...res, fullUrl });
    qc.invalidateQueries({ queryKey: ["invites", patientId] });
    pushToast("24h single-use invite created.", "success");
  };

  const shareInvite = async (url: string) => {
    if (navigator.share) {
      await navigator.share({ title: "SwasthSaathi Family Invite", url });
    } else {
      await navigator.clipboard?.writeText(url);
      pushToast("Invite link copied.", "success");
    }
  };

  const sendNudge = async () => {
    if (!patientId) return;
    await apiFetch(`/patients/${patientId}/nudge`, {
      method: "POST",
      body: JSON.stringify({ message: nudgeMsg })
    });
    setNudgeMsg("");
    pushToast("Friendly reminder nudge sent!", "success");
  };

  const openWhatsAppSummary = async () => {
    if (!patientId) return;
    const res = await apiFetch<{ whatsapp_url: string }>(`/patients/${patientId}/whatsapp-summary`);
    window.open(res.whatsapp_url, "_blank", "noopener,noreferrer");
  };

  const saveCard = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!patientId) return;
    await apiFetch(`/patients/${patientId}/emergency-card`, {
      method: "PUT",
      body: JSON.stringify({
        blood_group: bloodGroup,
        allergies,
        emergency_contacts: contacts,
        notes: cardNotes
      })
    });
    qc.invalidateQueries({ queryKey: ["emergency-card", patientId] });
    pushToast("Emergency card saved.", "success");
  };

  const emergencyQrPayload = card
    ? `SwasthSaathi Emergency Card (self-reported)\nName: ${card.name}, Age: ${card.age ?? "-"}\nBlood: ${card.blood_group || "-"}\nAllergies: ${card.allergies || "None listed"}\nMedicines: ${(card.current_medicines || []).join(", ")}\nContacts: ${card.emergency_contacts || "-"}`
    : "";

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold">{t("family.title")}</h1>

      {/* Caregiver Home: Linked Patients */}
      <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
        <h2 className="font-bold text-lg">{t("family.linkedPatients")}</h2>
        {!overview || overview.length === 0 ? (
          <p className="text-sm text-[var(--ss-muted)]">{t("family.noFamily")}</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {overview.map((p) => (
              <div
                key={p.patient_id}
                onClick={() => setActivePatientId(p.patient_id)}
                className={`rounded-xl border p-3.5 cursor-pointer space-y-2 ${
                  patientId === p.patient_id ? "border-teal-700 ring-2 ring-teal-500/20" : "border-[var(--ss-border)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-bold">{p.name} {p.age ? `(${p.age})` : ""}</p>
                    <p className="text-xs text-[var(--ss-muted)]">Role: {p.role}</p>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                      p.status_chip === "on_track"
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-amber-100 text-amber-950"
                    }`}
                  >
                    {p.status_chip === "on_track" ? t("family.onTrack") : t("family.needsAttention")}
                  </span>
                </div>
                <div className="text-xs text-[var(--ss-muted)] flex justify-between">
                  <span>Adherence: {p.adherence_percent}%</span>
                  <span>Missed: {p.missed_count} · Refills: {p.refill_count}</span>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setActivePatientId(p.patient_id);
                    nav("/today");
                  }}
                  className="text-xs font-semibold text-teal-800 dark:text-teal-300 underline"
                >
                  Open Today&apos;s schedule →
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Legacy code claim migration helper */}
        <div className="pt-2 border-t border-[var(--ss-border)] flex flex-wrap gap-2 items-center">
          <input
            type="text"
            placeholder="Legacy family code (e.g. RK62)"
            value={legacyCode}
            onChange={(e) => setLegacyCode(e.target.value)}
            className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
          />
          <button
            type="button"
            onClick={async () => {
              try {
                await apiFetch("/family/legacy-code", {
                  method: "POST",
                  body: JSON.stringify({ family_code: legacyCode })
                });
                setLegacyCode("");
                qc.invalidateQueries({ queryKey: ["caregiver-overview"] });
                pushToast("Linked via family code.", "success");
              } catch (err: any) {
                pushToast(err.message, "error");
              }
            }}
            className="touch-target px-4 py-2 rounded-xl border border-[var(--ss-border)] text-sm font-semibold"
          >
            Join by code
          </button>
        </div>
      </section>

      {/* Nudge + WhatsApp Summary */}
      {patientId && (
        <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={nudgeMsg}
              onChange={(e) => setNudgeMsg(e.target.value)}
              placeholder="Papa, have you taken your afternoon tablet?"
              className="flex-1 touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
            />
            <button
              type="button"
              onClick={sendNudge}
              className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <Bell className="w-4 h-4" /> {t("family.nudge")}
            </button>
            <button
              type="button"
              onClick={openWhatsAppSummary}
              className="touch-target px-4 py-2 rounded-xl bg-emerald-700 text-white text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <MessageCircle className="w-4 h-4" /> {t("family.whatsappShare")}
            </button>
          </div>
        </section>
      )}

      {/* Owner Invite & Caregiver Access Management */}
      {patientId && isOwner && (
        <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-4">
          <h2 className="font-bold text-lg inline-flex items-center gap-2">
            <UserPlus className="w-5 h-5 text-teal-700" /> {t("family.inviteTitle")}
          </h2>
          <div className="flex flex-wrap gap-2 items-center">
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value as "caregiver" | "viewer")}
              className="touch-target rounded-xl border border-[var(--ss-border)] bg-[var(--ss-surface)] px-3 text-sm"
            >
              <option value="caregiver">Caregiver (alerts + view)</option>
              <option value="viewer">Viewer (read-only)</option>
            </select>
            <button
              type="button"
              onClick={createInvite}
              className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-1.5"
            >
              <QrCode className="w-4 h-4" /> {t("family.createInvite")}
            </button>
          </div>

          {latestInvite && (
            <div className="rounded-xl border border-teal-300 bg-teal-50 dark:bg-teal-950/40 p-4 flex flex-col sm:flex-row items-center gap-4">
              <div className="bg-white p-2 rounded-xl">
                <QRCodeSVG value={latestInvite.fullUrl} size={120} />
              </div>
              <div className="space-y-2 text-xs min-w-0 flex-1">
                <p className="font-bold text-sm">Single-use invite ({latestInvite.role})</p>
                <p className="break-all font-mono">{latestInvite.fullUrl}</p>
                <button
                  type="button"
                  onClick={() => shareInvite(latestInvite.fullUrl)}
                  className="touch-target px-3 py-1.5 rounded-lg bg-teal-700 text-white font-semibold inline-flex items-center gap-1"
                >
                  <Share2 className="w-3.5 h-3.5" /> Share / <Copy className="w-3.5 h-3.5" /> Copy
                </button>
              </div>
            </div>
          )}

          {/* Active Caregivers & Privacy Toggle */}
          <div className="space-y-2">
            {(caregivers || [])
              .filter((c) => c.role !== "owner")
              .map((c) => (
                <div
                  key={c.link_id}
                  className="rounded-xl border border-[var(--ss-border)] p-3 flex flex-wrap items-center justify-between gap-2 text-sm"
                >
                  <div>
                    <p className="font-semibold">{c.name} ({c.role})</p>
                    <label className="text-xs inline-flex items-center gap-1.5 mt-1 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={!c.share_medicine_names}
                        onChange={async (e) => {
                          await apiFetch(`/patients/${patientId}/caregivers/${c.link_id}`, {
                            method: "PATCH",
                            body: JSON.stringify({ share_medicine_names: !e.target.checked })
                          });
                          qc.invalidateQueries({ queryKey: ["caregivers", patientId] });
                        }}
                        className="accent-teal-700"
                      />
                      <EyeOff className="w-3.5 h-3.5" />
                      <span>{t("family.hideNamesToggle")}</span>
                    </label>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch(`/patients/${patientId}/caregivers/${c.link_id}`, { method: "DELETE" });
                      qc.invalidateQueries({ queryKey: ["caregivers", patientId] });
                      pushToast("Caregiver access revoked.", "info");
                    }}
                    className="touch-target px-3 py-1.5 rounded-xl border border-rose-700 text-rose-700 text-xs font-semibold inline-flex items-center gap-1"
                  >
                    <UserX className="w-4 h-4" /> {t("family.revoke")}
                  </button>
                </div>
              ))}
          </div>

          {/* Pending/Used Invites */}
          {(invites || []).length > 0 && (
            <div className="text-xs space-y-1">
              <p className="font-semibold text-[var(--ss-muted)]">Recent invites</p>
              {(invites || []).slice(0, 5).map((inv) => (
                <div key={inv.id} className="flex items-center justify-between py-1 border-b border-[var(--ss-border)]">
                  <span>{inv.role} — <strong>{inv.status}</strong></span>
                  {inv.status === "pending" && (
                    <button
                      type="button"
                      onClick={async () => {
                        await apiFetch(`/patients/${patientId}/invites/${inv.id}`, { method: "DELETE" });
                        qc.invalidateQueries({ queryKey: ["invites", patientId] });
                      }}
                      className="text-rose-700 underline"
                    >
                      Revoke
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Activity Feed */}
      {patientId && (
        <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
          <h2 className="font-bold text-lg inline-flex items-center gap-2">
            <Activity className="w-5 h-5 text-teal-700" /> Activity feed
          </h2>
          {(activity || []).length === 0 ? (
            <p className="text-sm text-[var(--ss-muted)]">No recent events yet.</p>
          ) : (
            <ul className="space-y-1.5 text-sm">
              {(activity || []).slice(0, 12).map((ev, i) => (
                <li key={i} className="flex justify-between gap-2 border-b border-[var(--ss-border)] pb-1">
                  <span>{ev.summary}</span>
                  <span className="text-xs text-[var(--ss-muted)] shrink-0">{ev.timestamp.slice(0, 16).replace("T", " ")}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* Emergency Card (Self-Reported) */}
      {patientId && card && (
        <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="font-bold text-lg inline-flex items-center gap-2">
              <HeartPulse className="w-5 h-5 text-rose-600" /> {t("family.emergencyCard")}
            </h2>
            <button
              type="button"
              onClick={() => setLockScreenCard((v) => !v)}
              className="touch-target px-3 py-1.5 rounded-xl border border-[var(--ss-border)] text-xs font-semibold"
            >
              {lockScreenCard ? "Edit card" : "Lock-screen view + QR"}
            </button>
          </div>
          <p className="text-xs text-amber-800 dark:text-amber-200 inline-flex items-center gap-1">
            <ShieldAlert className="w-4 h-4 shrink-0" /> {card.disclaimer}
          </p>

          {lockScreenCard ? (
            <div className="rounded-2xl bg-slate-900 text-white p-5 flex flex-col sm:flex-row gap-4 items-center">
              <div className="bg-white p-2 rounded-xl">
                <QRCodeSVG value={emergencyQrPayload} size={130} />
              </div>
              <div className="space-y-1 text-sm">
                <p className="text-xs uppercase tracking-wider text-rose-300 font-bold">
                  EMERGENCY INFO (SELF-REPORTED)
                </p>
                <p className="text-lg font-bold">{card.name}, {card.age ?? "-"} yrs · Blood: {card.blood_group || "—"}</p>
                <p><strong>Allergies:</strong> {card.allergies || "None listed"}</p>
                <p><strong>Medicines:</strong> {(card.current_medicines || []).join(", ") || "None listed"}</p>
                <p><strong>Emergency contact:</strong> {card.emergency_contacts || "—"}</p>
              </div>
            </div>
          ) : (
            <form onSubmit={saveCard} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                placeholder="Blood group (e.g. O+)"
                value={bloodGroup}
                onChange={(e) => setBloodGroup(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <input
                type="text"
                placeholder="Allergies (self-reported)"
                value={allergies}
                onChange={(e) => setAllergies(e.target.value)}
                className="touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <input
                type="text"
                placeholder="Emergency contact name & phone"
                value={contacts}
                onChange={(e) => setContacts(e.target.value)}
                className="sm:col-span-2 touch-target rounded-xl border border-[var(--ss-border)] bg-transparent px-3 text-sm"
              />
              <button
                type="submit"
                disabled={!isOwner}
                className="touch-target px-4 py-2 rounded-xl bg-teal-700 text-white text-sm font-semibold disabled:opacity-50"
              >
                {t("family.saveCard")}
              </button>
            </form>
          )}
        </section>
      )}
    </div>
  );
}
