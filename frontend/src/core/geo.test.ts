// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { areaHa, formatBoundary, parseBoundary, pointInBoundary, toPosition } from "./geo";
import type { LonLat } from "./types";

const RING: LonLat[] = [[11, 48], [11.01, 48], [11.01, 48.01], [11, 48.01], [11, 48]];

describe("parseBoundary", () => {
  it("liest GPX-Tracks über Segmente hinweg und schließt sie", () => {
    const gpx = `<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><wpt lat="1" lon="1"/><trk>
      <trkseg><trkpt lat="48" lon="11"/><trkpt lat="48" lon="11.01"/></trkseg>
      <trkseg><trkpt lat="48.01" lon="11.01"><ele>500</ele></trkpt><trkpt lat="48.01" lon="11"/></trkseg></trk></gpx>`;
    expect(parseBoundary("\uFEFF" + gpx)).toEqual([[RING]]);
  });
  it("liest KML mit Loch und mehreren Flächen", () => {
    const c = (r: LonLat[]) => `<LinearRing><coordinates>\n${r.map((p) => `${p.join(",")},0`).join("\n ")}\n</coordinates></LinearRing>`;
    const poly = `<Polygon><outerBoundaryIs>${c(RING)}</outerBoundaryIs><innerBoundaryIs>${c(RING)}</innerBoundaryIs></Polygon>`;
    const kml = `<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><MultiGeometry>${poly}${poly}</MultiGeometry></Placemark><Placemark><LineString><coordinates>1,1 2,2 3,3</coordinates></LineString></Placemark></Document></kml>`;
    expect(parseBoundary(kml)).toEqual([[RING, RING], [RING, RING]]);
  });
  it("nimmt Linien nur, wenn es keine Flächen gibt", () => {
    const line = { type: "Feature", geometry: { type: "LineString", coordinates: RING.slice(0, 4) } };
    const poly = { type: "Feature", geometry: { type: "MultiPolygon", coordinates: [[RING]] } };
    expect(parseBoundary(JSON.stringify({ type: "FeatureCollection", features: [line] }))).toEqual([[RING]]);
    expect(parseBoundary(JSON.stringify({ type: "FeatureCollection", features: [line, poly, { type: "Feature", geometry: null }] }))).toEqual([[RING]]);
  });
  it("erklärt Fehler", () => {
    const utm = { type: "Polygon", coordinates: [[[691000, 5334000], [692000, 5334000], [692000, 5335000]]] };
    expect(() => parseBoundary(JSON.stringify(utm))).toThrow("WGS 84");
    expect(() => parseBoundary("PK\u0003\u0004")).toThrow("KMZ");
    expect(() => parseBoundary("<gpx><trk>")).toThrow("beschädigt");
    expect(() => parseBoundary('{"type":"Point","coordinates":[11,48]}')).toThrow("keine Fläche");
    expect(() => parseBoundary("lat;lon")).toThrow("Unbekanntes Format");
  });
});

it("berechnet Hektar abzüglich Löcher", () => {
  // 0,01° × 0,01° bei 48° N: 1111,95 m × 743,98 m
  expect(areaHa([[RING]])).toBeCloseTo(82.7, 0);
  expect(areaHa([[RING, RING]])).toBeCloseTo(0, 6);
});

it("prüft Positionen", () => {
  expect(toPosition(48.12345678, 9.5)).toEqual({ lat: 48.123457, lon: 9.5 });
  for (const [lat, lon] of [[NaN, 9], [91, 9], [48, 181], [0, 0]]) expect(toPosition(lat, lon)).toBeNull();
});

it("Punkt in der Grenze, Loch ausgenommen", () => {
  const square = (a: number, b: number): [number, number][] => [[a, a], [b, a], [b, b], [a, b], [a, a]];
  const boundary = [[square(0, 10), square(4, 6)], [square(20, 21)]];
  expect(pointInBoundary([1, 1], boundary)).toBe(true);
  expect(pointInBoundary([5, 5], boundary)).toBe(false);
  expect(pointInBoundary([20.5, 20.5], boundary)).toBe(true);
  expect(pointInBoundary([15, 5], boundary)).toBe(false);
  expect(pointInBoundary([1, 1], [])).toBe(false);
});

it("exportiert so, dass der eigene Import dasselbe ergibt", () => {
  const hole: LonLat[] = [[11.002, 48.002], [11.004, 48.002], [11.004, 48.004], [11.002, 48.002]];
  const boundary = [[RING, hole], [RING]];
  const name = 'Moos & <Wald> "1"';
  expect(parseBoundary(formatBoundary(boundary, name, "geojson"))).toEqual(boundary);
  expect(parseBoundary(formatBoundary(boundary, name, "kml"))).toEqual(boundary);
  const doc = new DOMParser().parseFromString(formatBoundary(boundary, name, "kml"), "application/xml");
  expect(doc.getElementsByTagName("name")[0].textContent).toBe(name);
  // GPX hat keine Löcher: jeder Ring einzeln
  expect(parseBoundary(formatBoundary(boundary, name, "gpx"))).toEqual([[RING], [hole], [RING]]);
});
