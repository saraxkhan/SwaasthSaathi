import "@testing-library/jest-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import i18n from "../i18n";
import WelcomePage from "../pages/WelcomePage";
import OnboardingPage from "../pages/OnboardingPage";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <I18nextProvider i18n={i18n}>
        <MemoryRouter>{ui}</MemoryRouter>
      </I18nextProvider>
    </QueryClientProvider>
  );
}

describe("Welcome and Onboarding UX", () => {
  it("renders WelcomePage with demo mode button, auth tabs, and non-medical disclaimer", () => {
    wrap(<WelcomePage />);
    expect(screen.getByRole("button", { name: /Demo Mode/i })).toBeInTheDocument();
    expect(screen.getByRole("tablist")).toBeInTheDocument();
    expect(screen.getByText(/does not give medical advice/i)).toBeInTheDocument();
  });

  it("renders OnboardingPage step 1 with skip option and language buttons", () => {
    wrap(<OnboardingPage />);
    expect(screen.getByText(/Step 1 \/ 3/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Skip for now/i })).toBeInTheDocument();
  });
});
