import { useEffect, useState } from "react";
import { Navigate, Outlet } from "react-router-dom";
import { apiFetch } from "../lib/api";
import { useAppStore, UserProfile } from "../store/useAppStore";

export function AuthGuard() {
  const user = useAppStore((s) => s.user);
  const setUser = useAppStore((s) => s.setUser);
  const setActivePatientId = useAppStore((s) => s.setActivePatientId);
  const activePatientId = useAppStore((s) => s.activePatientId);
  const [checking, setChecking] = useState(!user);

  useEffect(() => {
    let alive = true;
    apiFetch<UserProfile>("/auth/me")
      .then(async (u) => {
        if (!alive) return;
        setUser(u);
        if (!activePatientId) {
          const pts = await apiFetch<Array<{ id: number }>>("/patients").catch(() => []);
          if (alive && pts.length > 0) setActivePatientId(pts[0].id);
        }
      })
      .catch(() => {
        if (alive && navigator.onLine) setUser(null);
      })
      .finally(() => {
        if (alive) setChecking(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  if (checking) {
    return (
      <div className="min-h-screen grid place-items-center text-sm text-slate-600">
        Loading SwasthSaathi...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/welcome" replace />;
  }
  return <Outlet />;
}
