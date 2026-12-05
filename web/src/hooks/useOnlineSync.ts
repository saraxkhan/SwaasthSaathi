import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { flushOfflineDoseQueue } from "../lib/api";
import { listQueuedDoseActions } from "../lib/offlineDb";
import { useAppStore } from "../store/useAppStore";

export function useOnlineSync() {
  const [online, setOnline] = useState(() =>
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [queuedCount, setQueuedCount] = useState(0);
  const qc = useQueryClient();
  const { lastSyncedAt, setLastSyncedAt, addToast } = useAppStore();

  const refreshQueueCount = async () => {
    try {
      const items = await listQueuedDoseActions();
      setQueuedCount(items.length);
    } catch {
      setQueuedCount(0);
    }
  };

  const syncNow = async () => {
    if (!navigator.onLine) return;
    const synced = await flushOfflineDoseQueue();
    await refreshQueueCount();
    setLastSyncedAt(new Date().toISOString());
    if (synced > 0) {
      addToast(`Synced ${synced} offline dose update(s).`, "success");
      qc.invalidateQueries();
    }
  };

  useEffect(() => {
    refreshQueueCount();
    if (typeof navigator !== "undefined" && navigator.onLine) {
      syncNow();
    }
    const onOnline = () => {
      setOnline(true);
      syncNow();
    };
    const onOffline = () => setOnline(false);
    const onQueueChanged = () => {
      refreshQueueCount();
    };
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    window.addEventListener("ss-queue-changed", onQueueChanged);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("ss-queue-changed", onQueueChanged);
    };
  }, []);

  return { online, queuedCount, lastSyncedAt, refreshQueueCount, syncNow };
}
