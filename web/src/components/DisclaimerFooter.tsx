import { ShieldAlert } from "lucide-react";
import { useTranslation } from "react-i18next";

export function DisclaimerFooter() {
  const { t } = useTranslation();
  return (
    <footer
      role="contentinfo"
      className="mt-8 border-t border-slate-200 dark:border-slate-700 pt-4 pb-20 md:pb-6 text-xs text-slate-600 dark:text-slate-300 flex items-start gap-2"
    >
      <ShieldAlert className="w-4 h-4 shrink-0 text-teal-700 dark:text-teal-400 mt-0.5" aria-hidden="true" />
      <p>{t("app.disclaimer")}</p>
    </footer>
  );
}
