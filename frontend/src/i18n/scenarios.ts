type Lang = "en" | "mk";

const names: Record<Lang, Record<string, string>> = {
  en: {
    "skopje-s00-s1": "Skopje schematic — no disruption",
    "skopje-s02-s1": "Skopje schematic — earthquake and Stone Bridge",
    "skopje-s04-s1": "Skopje schematic — both bridges closed",
    "skopje-s08-s1": "Skopje schematic — all links closed",
    "skopje-quiet-s1": "Skopje — no disruption",
    "skopje-quake-s1": "Centar earthquake — damaged bridges",
    "toy-s00-s1": "Toy network — no disruption",
    "toy-s01-s1": "Toy network — early group on a closed link",
    "toy-s02-s1": "Toy network — late group",
    "toy-s03-s1": "Toy network — contradictory report",
    "toy-s04-s1": "Toy network — shelter loses capacity",
    "toy-s05-s1": "Toy network — expired report",
    "toy-s06-s1": "Toy network — uncertain link",
    "toy-s07-s1": "Toy network — limited access",
    "toy-s08-s1": "Toy network — no path",
    "toy-s09-s1": "Toy network — rejected plan",
    "access-s07-s1": "Toy network — limited access",
    "balkan-b01-s1": "Balkan corridor — specialties and diversion",
  },
  mk: {
    "skopje-s00-s1": "Скопје, шема – без прекин",
    "skopje-s02-s1": "Скопје, шема – земјотрес и Камен мост",
    "skopje-s04-s1": "Скопје, шема – двата моста затворени",
    "skopje-s08-s1": "Скопје, шема – сите врски затворени",
    "skopje-quiet-s1": "Скопје без прекин",
    "skopje-quake-s1": "Земјотрес во Центар – оштетени мостови",
    "toy-s00-s1": "Играчка мрежа – без прекин",
    "toy-s01-s1": "Играчка мрежа – рана група на затворена врска",
    "toy-s02-s1": "Играчка мрежа – доцна група",
    "toy-s03-s1": "Играчка мрежа – противречен извештај",
    "toy-s04-s1": "Играчка мрежа – засолништето губи капацитет",
    "toy-s05-s1": "Играчка мрежа – истечен извештај",
    "toy-s06-s1": "Играчка мрежа – несигурна врска",
    "toy-s07-s1": "Играчка мрежа – ограничен пристап",
    "toy-s08-s1": "Играчка мрежа – нема пат",
    "toy-s09-s1": "Играчка мрежа – одбиен план",
    "access-s07-s1": "Играчка мрежа – ограничен пристап",
    "balkan-b01-s1": "Балкански коридор – специцијалности и пренасочување",
  },
};

export function scenarioLabel(lang: Lang, id: string, fallback: string): string {
  return names[lang][id] ?? names.en[id] ?? fallback;
}

export const GLOSSARY = [
  ["евакуација", "evacuation"],
  ["засолниште", "shelter"],
  ["кордон", "cordon"],
  ["раселени", "displaced"],
  ["испраќање екипи", "dispatch"],
  ["брза помош", "ambulance"],
  ["семафор", "traffic signal"],
  ["хоризонт", "planning horizon"],
  ["вежба", "exercise (not a live incident)"],
] as const;
