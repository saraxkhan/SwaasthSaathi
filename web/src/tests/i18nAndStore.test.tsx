import "@testing-library/jest-dom";
import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it } from "vitest";
import en from "../i18n/en.json";
import hi from "../i18n/hi.json";
import i18n from "../i18n";
import { DisclaimerFooter } from "../components/DisclaimerFooter";
import { useAppStore } from "../store/useAppStore";

function flatten(obj: Record<string, any>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) => {
    const p = prefix ? `${prefix}.${k}` : k;
    return v && typeof v === "object" ? flatten(v, p) : [p];
  });
}

describe("i18n and accessibility basics", () => {
  it("keeps 100% key parity between en.json and hi.json", () => {
    expect(flatten(en).sort()).toEqual(flatten(hi).sort());
  });

  it("renders mandatory non-medical-advice disclaimer", () => {
    render(
      <I18nextProvider i18n={i18n}>
        <DisclaimerFooter />
      </I18nextProvider>
    );
    expect(screen.getByText(/does not give medical advice/i)).toBeInTheDocument();
  });

  it("updates text scale and elder mode in app store", () => {
    useAppStore.getState().setTextScalePct(150);
    useAppStore.getState().setElderMode(true);
    expect(useAppStore.getState().textScalePct).toBe(150);
    expect(useAppStore.getState().elderMode).toBe(true);
  });
});
