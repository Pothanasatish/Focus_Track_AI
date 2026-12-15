import i18n from "i18next";
import LanguageDetector from "i18next-browser-languagedetector";
import { initReactI18next } from "react-i18next";

import en from "./locales/en/translation.json";
import te from "./locales/te/translation.json";
import hi from "./locales/hi/translation.json";
import ta from "./locales/ta/translation.json";
import ml from "./locales/ml/translation.json";
import kn from "./locales/kn/translation.json";

export const SUPPORTED_LANGUAGES = [
  { code: "en", nativeName: "English" },
  { code: "te", nativeName: "తెలుగు" },
  { code: "hi", nativeName: "हिन्दी" },
  { code: "ta", nativeName: "தமிழ்" },
  { code: "ml", nativeName: "മലയാളം" },
  { code: "kn", nativeName: "ಕನ್ನಡ" },
];

export const LANGUAGE_STORAGE_KEY = "focustrack_language";

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      te: { translation: te },
      hi: { translation: hi },
      ta: { translation: ta },
      ml: { translation: ml },
      kn: { translation: kn },
    },
    fallbackLng: "en",
    supportedLngs: ["en", "te", "hi", "ta", "ml", "kn"],
    detection: {
      order: ["localStorage", "navigator"],
      lookupLocalStorage: LANGUAGE_STORAGE_KEY,
      caches: ["localStorage"],
    },
    interpolation: {
      escapeValue: false,
    },
  });

export default i18n;
