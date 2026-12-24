import en from "./en.json";
import mk from "./mk.json";

export type Lang = "en" | "mk";
export type Key = keyof typeof en;
export type Params = Record<string, string | number>;

const tables: Record<Lang, Record<Key, string>> = { en, mk };

export function localeOf(lang: Lang): string {
  return lang === "mk" ? "mk-MK" : "en-GB";
}

export function translate(lang: Lang, key: Key, params?: Params): string {
  let text = tables[lang][key] ?? tables.en[key] ?? String(key);
  if (params) {
    for (const [name, value] of Object.entries(params)) {
      text = text.replaceAll(`{${name}}`, String(value));
    }
  }
  return text;
}

export function formatNumber(lang: Lang, value: number): string {
  return new Intl.NumberFormat(localeOf(lang)).format(value);
}

export function formatDateTime(lang: Lang, date: Date): string {
  return new Intl.DateTimeFormat(localeOf(lang), {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Skopje",
  }).format(date);
}

export function plural(lang: Lang, stem: string, n: number): string {
  const rule = new Intl.PluralRules(localeOf(lang)).select(n);
  const keyed = `${stem}_${rule}` as Key;
  const fallback = `${stem}_other` as Key;
  return translate(lang, keyed in tables.en ? keyed : fallback, { n });
}

export function formatClock(lang: Lang, seconds: number, units: "seconds" | "minutes"): string {
  if (units === "minutes") {
    const minutes = seconds / 60;
    const n = Number.isInteger(minutes) ? String(minutes) : minutes.toFixed(1);
    return translate(lang, "clockMin", { n });
  }
  return translate(lang, "clockSec", { n: seconds });
}

export function apiErrorKey(code: string): Key {
  const key = `err_${code}` as Key;
  return key in tables.en ? key : "err_generic";
}

export { GLOSSARY, scenarioLabel } from "./scenarios";
export { keysOf } from "./keys";
