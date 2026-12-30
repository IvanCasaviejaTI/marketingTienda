import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import es from "./locales/es.json";
import en from "./locales/en.json";
import pt from "./locales/pt.json";
import { textosMias } from "./cenefas/textosMias";

const STORAGE_KEY = "mktg_lang";

export const LANGUAGES = [
  { code: "es", label: "Español", country: "ES" },
  { code: "en", label: "English", country: "GB" },
  { code: "pt", label: "Português", country: "BR" },
] as const;

export type LangCode = "es" | "en" | "pt";

i18n.use(initReactI18next).init({
  resources: {
    es: { translation: es },
    en: { translation: en },
    pt: { translation: pt },
  },
  lng: "es",
  fallbackLng: "es",
  interpolation: { escapeValue: false },
  initImmediate: false,   // synchronous init — resources are in-memory JSON, no async work needed
  react: {
    useSuspense: false,   // prevents suspending while server already rendered translated content
  },
});

// Textos que viven fuera de los JSON (ver lib/cenefas/textosMias.ts): se suman
// a la traducción ya cargada, sin pisar nada de lo que haya.
for (const lang of ["es", "en", "pt"] as const) {
  i18n.addResourceBundle(lang, "translation", { cenefasMias: textosMias[lang] }, true, false);
}

export function setLanguage(code: LangCode) {
  i18n.changeLanguage(code);
  if (typeof window !== "undefined") localStorage.setItem(STORAGE_KEY, code);
}

export default i18n;
