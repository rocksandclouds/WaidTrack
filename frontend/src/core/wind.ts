import type { FacilityKind, Position, Wind, WindStep } from "./types";
import { FACILITY_KINDS } from "./facilities";

/** 16 Sektoren im Uhrzeigersinn ab Nord */
export const SECTORS = ["N", "NNO", "NO", "ONO", "O", "OSO", "SO", "SSO", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
const WIDTH = 360 / SECTORS.length;

/** darunter dreht der Wind leicht, die Richtung ist unsicher (km/h) */
export const CALM = 5;
/** Abstand zum No-Go-Bereich, ab dem es noch passt (Grad) */
const MARGIN = 15;

export const sectorOf = (direction: number): number => Math.round((((direction % 360) + 360) % 360) / WIDTH) % SECTORS.length;
export const compass = (direction: number): string => SECTORS[sectorOf(direction)];

export type Rating = "good" | "edge" | "bad" | "unset";
export const RATINGS: Record<Rating, { label: string; sign: string }> = {
  good: { label: "passt", sign: "✓" },
  edge: { label: "grenzwertig", sign: "!" },
  bad: { label: "No-Go", sign: "✕" },
  unset: { label: "kein No-Go-Wind hinterlegt", sign: "?" },
};

export const isStand = (kind: FacilityKind): boolean => FACILITY_KINDS[kind].group === "stand";

export const rate = (noGo: number[], step: Pick<WindStep, "direction" | "speed">): Rating => {
  if (!noGo.length) return "unset";
  if (noGo.includes(sectorOf(step.direction))) return "bad";
  const near = noGo.some((s) => {
    const d = Math.abs(((step.direction - s * WIDTH + 540) % 360) - 180);
    return d < WIDTH / 2 + MARGIN;
  });
  return near || step.speed < CALM ? "edge" : "good";
};

/** Reihenfolge in der Liste: passende Ansitze zuerst */
export const RANK: Record<Rating, number> = { good: 0, edge: 1, bad: 2, unset: 3 };

export const nearest = (steps: WindStep[], at: number): WindStep =>
  steps.reduce((best, s) => (Math.abs(s.at - at) < Math.abs(best.at - at) ? s : best));

/** Schritte ab jetzt (Unix-Zeit), höchstens drei Tage */
export const upcoming = (steps: WindStep[], now: number): WindStep[] => steps.filter((s) => s.at > now - 1800 && s.at <= now + 72 * 3600);

const dayOf = (at: number) => new Date(at * 1000).setHours(0, 0, 0, 0);
export const dayName = (at: number, now: number): string => {
  const days = Math.round((dayOf(at) - dayOf(now)) / 86_400_000);
  return ["heute", "morgen", "übermorgen"][days] ?? new Date(at * 1000).toLocaleDateString("de-DE", { weekday: "long" });
};
export const clock = (at: number): string => new Date(at * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });

/** Die nächsten Ansitze: Sonnenaufgang und -untergang */
export const sittings = (wind: Wind, now: number): { label: string; at: number }[] => {
  const last = wind.steps[wind.steps.length - 1].at;
  return wind.sun
    .flatMap(({ rise, set }) => [{ at: rise, part: "früh" }, { at: set, part: "Abend" }])
    .filter((s) => s.at > now && s.at <= last)
    .slice(0, 4)
    .map(({ at, part }) => ({ at, label: `${dayName(at, now)} ${part}`.replace(/^./, (c) => c.toUpperCase()) }));
};

/** Fläche, in die die Witterung zieht: Fächer von der Position weg, `direction` = woher der Wind kommt */
export const plume = (from: Position, direction: number, half: number, meters: number): [number, number][] => {
  const rad = Math.PI / 180;
  const points: [number, number][] = [[from.lat, from.lon]];
  for (let i = -4; i <= 4; i++) {
    const bearing = (direction + 180 + (i / 4) * half) * rad;
    points.push([
      from.lat + (meters * Math.cos(bearing)) / 111_320,
      from.lon + (meters * Math.sin(bearing)) / (111_320 * Math.cos(from.lat * rad)),
    ]);
  }
  return points;
};
