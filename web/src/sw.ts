/// <reference lib="webworker" />
import { clientsClaim } from "workbox-core";
import { ExpirationPlugin } from "workbox-expiration";
import { precacheAndRoute, cleanupOutdatedCaches } from "workbox-precaching";
import { registerRoute } from "workbox-routing";
import { CacheFirst, NetworkFirst, NetworkOnly } from "workbox-strategies";

declare let self: ServiceWorkerGlobalScope;

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

clientsClaim();
cleanupOutdatedCaches();
precacheAndRoute(self.__WB_MANIFEST || []);

// Auth endpoints: strictly NetworkFirst (never serve stale sensitive session tokens)
registerRoute(
  ({ url }) => url.pathname.startsWith("/api/v1/auth"),
  new NetworkOnly()
);

// Patient schedule & prescriptions: NetworkFirst so online syncs never show stale data, with offline fallback
registerRoute(
  ({ url, request }) =>
    request.method === "GET" &&
    (url.pathname.includes("/today") ||
      url.pathname.includes("/prescriptions") ||
      url.pathname.includes("/refills") ||
      url.pathname.includes("/adherence")),
  new NetworkFirst({
    cacheName: "ss-api-clinical",
    networkTimeoutSeconds: 3,
    plugins: [new ExpirationPlugin({ maxEntries: 50, maxAgeSeconds: 7 * 24 * 3600 })]
  })
);

// Static fonts & icons
registerRoute(
  ({ request }) => request.destination === "image" || request.destination === "font",
  new CacheFirst({
    cacheName: "ss-static-assets",
    plugins: [new ExpirationPlugin({ maxEntries: 60, maxAgeSeconds: 30 * 24 * 3600 })]
  })
);

// Offline fallback for page navigations
self.addEventListener("fetch", (event) => {
  if (event.request.mode === "navigate") {
    event.respondWith(
      fetch(event.request).catch(async () => {
        const cachedIndex = await caches.match("/index.html");
        return cachedIndex || (await caches.match("/offline.html")) || Response.error();
      })
    );
  }
});

// Web Push Notifications with interactive "Taken" / "Snooze 10 min" actions
self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  const title = data.title || "SwasthSaathi Reminder";
  const options: NotificationOptions = {
    body: data.body || "Time for your scheduled medicine.",
    icon: "/icons/icon-192.png",
    badge: "/icons/icon-192.png",
    tag: data.tag || "ss-dose-reminder",
    data: {
      doseEventId: data.dose_event_id,
      url: data.url || "/today"
    },
    actions: data.dose_event_id
      ? [
          { action: "take", title: "Taken ✓" },
          { action: "snooze", title: "Snooze 10 min" }
        ]
      : []
  } as NotificationOptions;
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const payload = event.notification.data || {};
  const doseId = payload.doseEventId;
  const action = event.action;

  if (doseId && (action === "take" || action === "snooze")) {
    const endpoint =
      action === "take" ? `/api/v1/doses/${doseId}/take` : `/api/v1/doses/${doseId}/snooze`;
    const body = JSON.stringify(action === "snooze" ? { snooze_minutes: 10 } : {});
    event.waitUntil(
      fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body
      }).catch(() => undefined)
    );
    return;
  }

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ("focus" in client) return client.focus();
      }
      return self.clients.openWindow(payload.url || "/today");
    })
  );
});

// Background Sync replay trigger for offline dose queue
self.addEventListener("sync", (event: any) => {
  if (event.tag === "ss-dose-sync") {
    event.waitUntil(
      self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
        for (const client of clients) {
          client.postMessage({ type: "SS_REPLAY_OFFLINE_QUEUE" });
        }
      })
    );
  }
});
