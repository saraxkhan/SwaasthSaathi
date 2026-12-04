import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./en.json";
import hi from "./hi.json";

const savedLang = typeof window !== "undefined" ? localStorage.getItem("ss_lang") || "en" : "en";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    hi: { translation: hi }
  },
  lng: savedLang,
  fallbackLng: "en",
  interpolation: {
    escapeValue: false
  }
});

export function setLanguage(lang: "en" | "hi") {
  i18n.changeLanguage(lang);
  if (typeof window !== "undefined") {
    localStorage.setItem("ss_lang", lang);
    document.documentElement.lang = lang;
  }
}

export default i18n;
