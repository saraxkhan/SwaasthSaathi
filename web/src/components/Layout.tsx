import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  CalendarCheck2,
  Camera,
  Clock,
  Download,
  RefreshCw,
  User,
  Users,
  Wifi,
  WifiOff
} from "lucide-react";
import { useRegisterSW } from "virtual:pwa-register/react";
import { useOnlineSync } from "../hooks/useOnlineSync";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { useAppStore } from "../store/useAppStore";
import { setLanguage } from "../i18n";
import { DisclaimerFooter } from "./DisclaimerFooter";

export function Layout() {
  const { t, i18n } = useTranslation();
  const { online, queuedCount, lastSyncedAt, syncNow } = useOnlineSync();
  const { canInstall, isIos, isInstalled, promptInstall } = usePwaInstall();
  const elderMode = useAppStore((s) => s.elderMode);
  const [dismissInstall, setDismissInstall] = useState(false);

  const {
    needRefresh: [needRefresh],
    updateServiceWorker
  } = useRegisterSW();

  const navItems = elderMode
    ? [
        { to: "/today", label: t("nav.today"), icon: CalendarCheck2 },
        { to: "/scan", label: t("nav.scan"), icon: Camera },
        { to: "/family", label: t("nav.family"), icon: Users },
        { to: "/me", label: t("nav.me"), icon: User }
      ]
    : [
        { to: "/today", label: t("nav.today"), icon: CalendarCheck2 },
        { to: "/scan", label: t("nav.scan"), icon: Camera },
        { to: "/timeline", label: t("nav.timeline"), icon: Clock },
        { to: "/family", label: t("nav.family"), icon: Users },
        { to: "/me", label: t("nav.me"), icon: User }
      ];

  return (
    <div className="min-h-screen flex flex-col md:flex-row">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-64 md:flex-col border-r border-slate-200 dark:border-slate-800 bg-[var(--ss-surface)] p-4 justify-between">
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <img src="/icons/icon-192.png" alt="" className="w-8 h-8 rounded-xl" />
              <span className="text-lg font-bold text-teal-700 dark:text-teal-300">
                {t("app.name")}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setLanguage(i18n.language === "hi" ? "en" : "hi")}
              className="px-2.5 py-1 rounded-lg border border-[var(--ss-border)] text-xs font-semibold"
            >
              {i18n.language === "hi" ? "EN" : "हिन्दी"}
            </button>
          </div>
          <nav aria-label="Main navigation" className="space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `touch-target flex items-center gap-3 px-3.5 py-2.5 rounded-xl font-semibold text-sm transition ${
                      isActive
                        ? "bg-teal-700 text-white"
                        : "hover:bg-slate-100 dark:hover:bg-slate-800"
                    }`
                  }
                >
                  <Icon className="w-5 h-5" aria-hidden="true" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>
        </div>
        <div className="text-xs text-[var(--ss-muted)] space-y-1">
          <div className="flex items-center gap-1.5 font-medium">
            {online ? (
              <Wifi className="w-4 h-4 text-teal-600" aria-hidden="true" />
            ) : (
              <WifiOff className="w-4 h-4 text-amber-600" aria-hidden="true" />
            )}
            <span>{online ? t("app.online") : t("app.offline")}</span>
          </div>
          {lastSyncedAt && (
            <p>
              {t("app.lastSynced")}: {new Date(lastSyncedAt).toLocaleTimeString()}
            </p>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col max-w-3xl w-full mx-auto px-4 pt-4 pb-24 md:pb-8">
        {/* Mobile Top Status Bar */}
        <header className="md:hidden flex items-center justify-between pb-3 mb-3 border-b border-[var(--ss-border)]">
          <div className="flex items-center gap-2">
            <img src="/icons/icon-192.png" alt="" className="w-7 h-7 rounded-lg" />
            <span className="text-lg font-bold text-teal-700 dark:text-teal-300">{t("app.name")}</span>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold ${
                online
                  ? "bg-teal-50 text-teal-800 border border-teal-200"
                  : "bg-amber-100 text-amber-900 border border-amber-300"
              }`}
            >
              {online ? <Wifi className="w-3.5 h-3.5" aria-hidden="true" /> : <WifiOff className="w-3.5 h-3.5" aria-hidden="true" />}
              {online ? t("app.online") : t("app.offline")}
            </span>
            <button
              type="button"
              onClick={() => setLanguage(i18n.language === "hi" ? "en" : "hi")}
              className="touch-target px-2.5 py-1 rounded-lg border border-[var(--ss-border)] text-xs font-semibold"
            >
              {i18n.language === "hi" ? "EN" : "हिन्दी"}
            </button>
          </div>
        </header>

        {/* Queued offline actions banner */}
        {queuedCount > 0 && (
          <button
            type="button"
            onClick={syncNow}
            className="mb-3 text-left rounded-xl bg-amber-50 border border-amber-200 px-4 py-2.5 text-sm text-amber-900 font-medium"
          >
            {t("app.syncingQueue", { count: queuedCount })}
          </button>
        )}

        {/* Service Worker update banner */}
        {needRefresh && (
          <div className="mb-3 rounded-xl bg-teal-50 border border-teal-200 px-4 py-2.5 flex items-center justify-between gap-2 text-sm">
            <span className="font-medium text-teal-900">{t("app.updateAvailable")}</span>
            <button
              type="button"
              onClick={() => updateServiceWorker(true)}
              className="touch-target inline-flex items-center gap-1.5 rounded-lg bg-teal-700 text-white px-3 py-1.5 font-semibold"
            >
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              {t("app.refresh")}
            </button>
          </div>
        )}

        {/* Custom PWA Install Banner */}
        {!dismissInstall && (canInstall || (isIos && !isInstalled)) && (
          <div className="mb-4 rounded-2xl bg-teal-900 text-white p-4 flex items-center justify-between gap-3">
            <div className="space-y-0.5 text-sm">
              <p className="font-bold">{t("app.installTitle")}</p>
              <p className="text-teal-100 text-xs">
                {canInstall ? t("app.installDesc") : t("app.iosInstallHint")}
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {canInstall && (
                <button
                  type="button"
                  onClick={() => promptInstall()}
                  className="touch-target inline-flex items-center gap-1.5 rounded-xl bg-white text-teal-900 px-3.5 py-2 text-sm font-bold"
                >
                  <Download className="w-4 h-4" aria-hidden="true" />
                  {t("app.installBtn")}
                </button>
              )}
              <button
                type="button"
                onClick={() => setDismissInstall(true)}
                aria-label={t("app.dismiss")}
                className="touch-target px-2 text-teal-200 hover:text-white"
              >
                ✕
              </button>
            </div>
          </div>
        )}

        <main className="flex-1">
          <Outlet />
        </main>

        <DisclaimerFooter />
      </div>

      {/* Mobile Bottom Tab Bar */}
      <nav
        aria-label="Mobile bottom navigation"
        className="md:hidden fixed bottom-0 inset-x-0 bg-[var(--ss-surface)] border-t border-[var(--ss-border)] flex justify-around items-center z-40 px-1 py-1"
      >
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `touch-target flex flex-col items-center justify-center px-2 py-1 rounded-xl text-xs font-semibold ${
                  isActive ? "text-teal-700 dark:text-teal-300" : "text-[var(--ss-muted)]"
                }`
              }
            >
              <Icon className="w-5 h-5 mb-0.5" aria-hidden="true" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>
    </div>
  );
}
