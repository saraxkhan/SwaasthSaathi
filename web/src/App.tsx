import { Suspense, lazy, useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthGuard } from "./components/AuthGuard";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { ToastContainer } from "./components/ToastContainer";
import { useAppStore } from "./store/useAppStore";

const WelcomePage = lazy(() => import("./pages/WelcomePage"));
const OnboardingPage = lazy(() => import("./pages/OnboardingPage"));
const TodayPage = lazy(() => import("./pages/TodayPage"));
const ScanPage = lazy(() => import("./pages/ScanPage"));
const TimelinePage = lazy(() => import("./pages/TimelinePage"));
const FamilyPage = lazy(() => import("./pages/FamilyPage"));
const MePage = lazy(() => import("./pages/MePage"));
const InviteAcceptPage = lazy(() => import("./pages/InviteAcceptPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000
    }
  }
});

function ThemeSync() {
  const { theme, textScalePct } = useAppStore();
  useEffect(() => {
    const root = document.documentElement;
    const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
    root.classList.toggle("dark", theme === "dark" || (theme === "system" && prefersDark));
    root.classList.toggle("high-contrast", theme === "contrast");
    root.style.setProperty("--ss-scale", String(textScalePct / 100));
  }, [theme, textScalePct]);
  return null;
}

export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ThemeSync />
        <BrowserRouter>
          <Suspense
            fallback={
              <div className="min-h-screen grid place-items-center text-sm text-slate-500">
                Loading SwasthSaathi...
              </div>
            }
          >
            <Routes>
              <Route path="/welcome" element={<WelcomePage />} />
              <Route path="/invite/:token" element={<InviteAcceptPage />} />
              <Route element={<AuthGuard />}>
                <Route path="/onboarding" element={<OnboardingPage />} />
                <Route path="/" element={<Layout />}>
                  <Route index element={<Navigate to="/today" replace />} />
                  <Route path="today" element={<TodayPage />} />
                  <Route path="scan" element={<ScanPage />} />
                  <Route path="timeline" element={<TimelinePage />} />
                  <Route path="family" element={<FamilyPage />} />
                  <Route path="me" element={<MePage />} />
                </Route>
              </Route>
            </Routes>
          </Suspense>
        </BrowserRouter>
        <ToastContainer />
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
