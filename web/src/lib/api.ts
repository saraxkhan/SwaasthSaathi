import {
  enqueueDoseAction,
  listQueuedDoseActions,
  removeQueuedDoseAction
} from "./offlineDb";

function getCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
  return m ? decodeURIComponent(m[2]) : "";
}

export async function apiFetch<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const url = path.startsWith("/api/") ? path : `/api/v1${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(init.headers || {});
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const method = (init.method || "GET").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCookie("ss_csrf") || localStorage.getItem("ss_csrf") || "";
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }

  const res = await fetch(url, { ...init, headers, credentials: "include" });
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  const ctype = res.headers.get("content-type") || "";
  if (ctype.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as T;
}

export async function flushOfflineDoseQueue(): Promise<number> {
  const queued = await listQueuedDoseActions();
  let synced = 0;
  for (const item of queued) {
    try {
      await apiFetch(`/api/v1/doses/${item.doseEventId}/${item.action}`, {
        method: "POST",
        body: JSON.stringify({
          reason: item.reason || "",
          snooze_minutes: item.snoozeMinutes || 15,
          client_event_id: item.clientEventId,
          acted_at: item.actedAt
        })
      });
      await removeQueuedDoseAction(item.id);
      if (typeof window !== "undefined") window.dispatchEvent(new Event("ss-queue-changed"));
      synced += 1;
    } catch {
      // keep queued until next online sync
    }
  }
  return synced;
}

export async function sendDoseAction(
  doseEventId: number,
  action: "take" | "skip" | "snooze" | "undo",
  opts: { reason?: string; snoozeMinutes?: number } = {}
): Promise<{ offlineQueued: boolean }> {
  const clientEventId =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random()}`;
  const actedAt = new Date().toISOString();

  if (typeof navigator !== "undefined" && !navigator.onLine && action !== "undo") {
    await enqueueDoseAction({
      id: clientEventId,
      doseEventId,
      action,
      reason: opts.reason,
      snoozeMinutes: opts.snoozeMinutes,
      actedAt,
      clientEventId
    });
    if (typeof window !== "undefined") window.dispatchEvent(new Event("ss-queue-changed"));
    return { offlineQueued: true };
  }

  try {
    await apiFetch(`/api/v1/doses/${doseEventId}/${action}`, {
      method: "POST",
      body: JSON.stringify({
        reason: opts.reason || "",
        snooze_minutes: opts.snoozeMinutes || 15,
        client_event_id: clientEventId,
        acted_at: actedAt
      })
    });
    return { offlineQueued: false };
  } catch (err) {
    if (action !== "undo") {
      await enqueueDoseAction({
        id: clientEventId,
        doseEventId,
        action,
        reason: opts.reason,
        snoozeMinutes: opts.snoozeMinutes,
        actedAt,
        clientEventId
      });
      if (typeof window !== "undefined") window.dispatchEvent(new Event("ss-queue-changed"));
      return { offlineQueued: true };
    }
    throw err;
  }
}
