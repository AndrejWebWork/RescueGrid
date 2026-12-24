import en from "./en.json";
import mk from "./mk.json";

export function keysOf(): { en: string[]; mk: string[] } {
  return { en: Object.keys(en).sort(), mk: Object.keys(mk).sort() };
}
