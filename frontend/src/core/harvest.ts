import type { Harvest, HarvestInput, Sex } from "./types";

// Listen wie in WaidLabel (seed.py), damit die Übernahme dorthin passt; andere Eingaben sind erlaubt
export const SPECIES = ["Reh", "Wildschwein", "Rotwild", "Damwild", "Sikawild", "Muffelwild", "Gamswild", "Fuchs", "Dachs", "Marder", "Waschbär", "Feldhase", "Wildkaninchen", "Fasan", "Wildente", "Wildgans", "Biber"];
const RED = ["Kalb", "Schmaltier", "Alttier", "Schmalspießer", "Hirsch"];
export const ANIMAL_TYPES: Record<string, string[]> = {
  Reh: ["Kitz", "Schmalreh", "Ricke", "Jährlingsbock", "Bock"],
  Rotwild: RED,
  Damwild: RED,
  Sikawild: RED,
  Muffelwild: ["Lamm", "Schmalschaf", "Schaf", "Jährlingswidder", "Widder"],
  Gamswild: ["Kitz", "Jährling", "Geiß", "Bock"],
  Wildschwein: ["Frischling", "Überläufer", "Bache", "Keiler"],
};

export const SEX_LABEL: Record<Sex, string> = { m: "männlich", w: "weiblich" };
const MALE = ["Bock", "Jährlingsbock", "Schmalspießer", "Hirsch", "Jährlingswidder", "Widder", "Keiler"];
const FEMALE = ["Schmalreh", "Ricke", "Schmaltier", "Alttier", "Schmalschaf", "Schaf", "Geiß", "Bache"];

/** Geschlecht, wenn es aus der Altersklasse eindeutig hervorgeht (Kitz, Überläufer … → null) */
export const sexOfType = (type: string): Sex | null => (MALE.includes(type) ? "m" : FEMALE.includes(type) ? "w" : null);

/** „Reh · Schmalreh“, „Wildschwein · Überläufer (männlich)“ */
export const harvestTitle = (h: Pick<HarvestInput, "species" | "animal_type" | "sex">): string => {
  const sex = h.sex && h.sex !== sexOfType(h.animal_type) ? ` (${SEX_LABEL[h.sex]})` : "";
  return `${h.species}${h.animal_type ? ` · ${h.animal_type}` : ""}${sex}`;
};

/** Jagdjahr (1. April bis 31. März): „2026-03-31“ → „2025/26“ */
export const huntingYear = (iso: string): string => {
  const [y, m] = iso.split("-").map(Number);
  const start = m >= 4 ? y : y - 1;
  return `${start}/${String((start + 1) % 100).padStart(2, "0")}`;
};

export const byYear = (rows: Harvest[]): { year: string; rows: Harvest[]; summary: string }[] => {
  const years = new Map<string, Harvest[]>();
  for (const r of rows) {
    const year = huntingYear(r.harvested_on);
    years.set(year, [...(years.get(year) ?? []), r]);
  }
  return [...years.entries()].sort((a, b) => b[0].localeCompare(a[0])).map(([year, list]) => {
    const count = new Map<string, number>();
    for (const r of list) count.set(r.species, (count.get(r.species) ?? 0) + 1);
    const summary = [...count.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "de")).map(([s, n]) => `${n} × ${s}`).join(", ");
    return { year, rows: list, summary };
  });
};

export const kgText = (grams: number | null): string => (grams ? String(grams / 1000).replace(".", ",") : "");

/** „12,5“ → 12500; leer → null; Unsinn → NaN */
export const parseKg = (text: string): number | null => {
  const t = text.trim().replace(/\s*kg$/i, "").replace(",", ".");
  if (!t) return null;
  return /^\d+(\.\d+)?$/.test(t) && Number(t) > 0 ? Math.round(Number(t) * 1000) : NaN;
};

export const formatDay = (iso: string): string => iso.split("-").reverse().join(".");
