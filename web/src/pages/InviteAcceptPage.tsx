import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { apiFetch } from "../lib/api";
import { useAppStore } from "../store/useAppStore";

export default function InviteAcceptPage() {
  const { token } = useParams();
  const navigate = useNavigate();
  const { setActivePatientId, addToast } = useAppStore();
  const [status, setStatus] = useState<"accepting" | "error">("accepting");
  const [errMsg, setErrMsg] = useState("");

  useEffect(() => {
    if (!token) return;
    apiFetch(`/api/v1/invites/${token}/accept`, { method: "POST" })
      .then((res) => {
        setActivePatientId(res.patient_id);
        addToast("Family invite accepted!", "success");
        navigate("/family");
      })
      .catch((e) => {
        setStatus("error");
        setErrMsg(e.message || "Invite invalid or expired. Please sign in first.");
      });
  }, [token]);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-6 text-center">
        {status === "accepting" ? (
          <p className="font-semibold">Joining family care circle...</p>
        ) : (
          <>
            <p className="font-semibold text-rose-700 dark:text-rose-300">{errMsg}</p>
            <button
              type="button"
              onClick={() => navigate("/welcome")}
              className="mt-4 touch-target px-5 py-2.5 rounded-xl bg-teal-700 text-white font-semibold"
            >
              Sign in / Create account
            </button>
          </>
        )}
      </div>
    </main>
  );
}
