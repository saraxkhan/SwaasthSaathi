import { openDB } from "idb";

export interface QueuedDoseAction {
  id: string;
  doseEventId: number;
  action: "take" | "skip" | "snooze";
  reason?: string;
  snoozeMinutes?: number;
  actedAt: string;
  clientEventId: string;
}

const DB_NAME = "swasthsaathi-offline";
const DB_VERSION = 1;

async function getDb() {
  return openDB(DB_NAME, DB_VERSION, {
    upgrade(db) {
      if (!db.objectStoreNames.contains("dose_queue")) {
        db.createObjectStore("dose_queue", { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains("schedule_cache")) {
        db.createObjectStore("schedule_cache", { keyPath: "patientId" });
      }
    }
  });
}

export async function enqueueDoseAction(item: QueuedDoseAction) {
  const db = await getDb();
  await db.put("dose_queue", item);
}

export async function listQueuedDoseActions(): Promise<QueuedDoseAction[]> {
  const db = await getDb();
  return db.getAll("dose_queue");
}

export const getQueuedDoseActions = listQueuedDoseActions;

export async function removeQueuedDoseAction(id: string) {
  const db = await getDb();
  await db.delete("dose_queue", id);
}

export async function cacheTodaySchedule(patientId: number, payload: unknown) {
  const db = await getDb();
  await db.put("schedule_cache", { patientId, payload, cachedAt: new Date().toISOString() });
}

export async function readCachedTodaySchedule(patientId: number) {
  const db = await getDb();
  return db.get("schedule_cache", patientId);
}
