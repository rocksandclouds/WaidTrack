import { expect, test } from "vitest";
import { compass, plume, rate, sectorOf, sittings, upcoming } from "./wind";

const at = (direction: number, speed = 12) => ({ direction, speed });

test("Himmelsrichtungen", () => {
  expect([0, 11, 12, 90, 225, 349, 359, 360].map(compass)).toEqual(["N", "N", "NNO", "O", "SW", "N", "N", "N"]);
  expect(sectorOf(-90)).toBe(12);
});

test("Bewertung", () => {
  // No-Go: Wind aus West
  expect(rate([12], at(270))).toBe("bad");
  expect(rate([12], at(259))).toBe("bad");
  expect(rate([12], at(250))).toBe("edge");
  expect(rate([12], at(240))).toBe("good");
  expect(rate([12], at(90))).toBe("good");
  // über Nord hinweg
  expect(rate([0], at(350))).toBe("bad");
  expect(rate([0], at(340))).toBe("edge");
  expect(rate([0], at(330))).toBe("good");
  expect(rate([15], at(3))).toBe("edge");
  // schwacher Wind dreht
  expect(rate([12], at(90, 3))).toBe("edge");
  expect(rate([12], at(270, 3))).toBe("bad");
  expect(rate([], at(270))).toBe("unset");
});

test("Witterung zieht mit dem Wind", () => {
  const p = plume({ lat: 48, lon: 11 }, 270, 20, 300);
  const [lat, lon] = p[5];
  expect(lat).toBeCloseTo(48, 6);
  expect((lon - 11) * 111_320 * Math.cos((48 * Math.PI) / 180)).toBeCloseTo(300, 3);
});

test("Zeiten", () => {
  const now = new Date(2027, 0, 1, 12, 10).getTime() / 1000;
  const sun = [0, 1, 2].map((d) => ({ rise: new Date(2027, 0, 1 + d, 8).getTime() / 1000, set: new Date(2027, 0, 1 + d, 16, 30).getTime() / 1000 }));
  const steps = Array.from({ length: 192 }, (_, i) => ({ at: new Date(2027, 0, 1).getTime() / 1000 + i * 1800, direction: 0, speed: 5, gusts: 9 }));
  expect(sittings({ steps, sun, fetched_at: 0 }, now).map((s) => s.label)).toEqual(["Heute Abend", "Morgen früh", "Morgen Abend", "Übermorgen früh"]);
  const next = upcoming(steps, now);
  expect(new Date(next[0].at * 1000).getHours()).toBe(12);
  expect(next[0].at).toBeLessThanOrEqual(now);
  expect(next.length).toBe(145);
});
