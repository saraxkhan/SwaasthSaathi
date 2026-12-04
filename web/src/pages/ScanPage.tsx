import { useTranslation } from "react-i18next";

export default function ScanPage() {
  const { t } = useTranslation();
  return (
    <section className="rounded-2xl border border-[var(--ss-border)] bg-[var(--ss-surface)] p-5">
      <h1 className="text-2xl font-bold">{t("scan.title")}</h1>
      <p className="mt-2 text-sm text-[var(--ss-muted)]">{t("scan.handwritingBanner")}</p>
    </section>
  );
}
