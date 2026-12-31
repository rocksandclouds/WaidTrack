import { describe, expect, it } from "vitest";
import { distance } from "./geo";
import { byYear, harvestTitle, huntingYear, parseKg } from "./harvest";
import { exifTime, fitSize } from "./photo";
import type { Harvest } from "./types";

describe("Strecke", () => {
  it("benennt Stücke", () => {
    expect(harvestTitle({ species: "Reh", animal_type: "Schmalreh", sex: "w" })).toBe("Reh · Schmalreh");
    expect(harvestTitle({ species: "Reh", animal_type: "Kitz", sex: "m" })).toBe("Reh · Kitz (männlich)");
    expect(harvestTitle({ species: "Fuchs", animal_type: "", sex: null })).toBe("Fuchs");
  });
  it("gruppiert nach Jagdjahr", () => {
    expect([huntingYear("2026-03-31"), huntingYear("2026-04-01"), huntingYear("2099-12-01")]).toEqual(["2025/26", "2026/27", "2099/00"]);
    const row = (id: number, harvested_on: string, species: string) => ({ id, harvested_on, species }) as Harvest;
    const years = byYear([row(1, "2026-05-01", "Fuchs"), row(2, "2026-06-01", "Reh"), row(3, "2026-07-01", "Reh"), row(4, "2026-01-01", "Reh")]);
    expect(years.map((y) => [y.year, y.summary])).toEqual([["2026/27", "2 × Reh, 1 × Fuchs"], ["2025/26", "1 × Reh"]]);
  });
  it("liest Gewichte", () => {
    expect([parseKg("12,5"), parseKg("8 kg"), parseKg(" "), parseKg("abc"), parseKg("0"), parseKg("-3")]).toEqual([12500, 8000, null, NaN, NaN, NaN]);
  });
  it("misst Entfernungen", () => {
    expect(distance({ lat: 48, lon: 11 }, { lat: 48.001, lon: 11 })).toBeCloseTo(111.2, 0);
  });
});

describe("Foto", () => {
  it("liest die Aufnahmezeit ohne Zeitzone", () => {
    expect(exifTime("2026:05:03 20:45:12")).toEqual({ day: "2026-05-03", time: "20:45" });
    expect(exifTime("0000:00:00 00:00:00")).toBeNull();
    expect(exifTime(undefined)).toBeNull();
  });
  it("verkleinert nur", () => {
    expect(fitSize(8000, 6000, 4000)).toEqual([4000, 3000]);
    expect(fitSize(800, 600, 4000)).toEqual([800, 600]);
  });
});
