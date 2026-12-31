import type { Boundary, LonLat, Position } from "./types";

/** auf 6 Nachkommastellen (ca. 10 cm) */
const round = (n: number) => Math.round(n * 1e6) / 1e6;

export const toPosition = (lat: number, lon: number): { lat: number; lon: number } | null =>
  Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 && !(lat === 0 && lon === 0)
    ? { lat: round(lat), lon: round(lon) }
    : null;

/** Entfernung in Metern */
export const distance = (a: Position, b: Position): number => {
  const rad = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 2 * 6_371_008.8 * Math.asin(Math.sqrt(h));
};

/** Fläche in Hektar (Kugel mit mittlerem Erdradius; für Reviergrößen genau genug) */
export const areaHa = (boundary: Boundary): number => {
  const rad = Math.PI / 180;
  const ring = (points: LonLat[]) => {
    let sum = 0;
    for (let i = 0; i < points.length - 1; i++) {
      const [lon1, lat1] = points[i];
      const [lon2, lat2] = points[i + 1];
      sum += (lon2 - lon1) * rad * (2 + Math.sin(lat1 * rad) + Math.sin(lat2 * rad));
    }
    return Math.abs((sum * 6_371_008.8 ** 2) / 2);
  };
  return boundary.reduce((total, [outer, ...holes]) => total + ring(outer) - holes.reduce((s, h) => s + ring(h), 0), 0) / 10_000;
};

/** Liegt der Punkt in der Grenze (Löcher zählen nicht dazu)? */
export const pointInBoundary = ([x, y]: LonLat, boundary: Boundary): boolean => {
  let inside = false;
  for (const ring of boundary.flat()) {
    for (let i = 0; i < ring.length - 1; i++) {
      const [x1, y1] = ring[i];
      const [x2, y2] = ring[i + 1];
      if (y1 > y !== y2 > y && x < x1 + ((y - y1) / (y2 - y1)) * (x2 - x1)) inside = !inside;
    }
  }
  return inside;
};

export type BoundaryFormat = "geojson" | "gpx" | "kml";

/** Reviergrenze als Dateiinhalt; GPX kennt keine Flächen, dort wird jeder Ring ein eigener Track */
export const formatBoundary = (boundary: Boundary, name: string, format: BoundaryFormat): string => {
  if (format === "geojson") {
    return JSON.stringify({ type: "FeatureCollection", features: [{ type: "Feature", properties: { name }, geometry: { type: "MultiPolygon", coordinates: boundary } }] });
  }
  const title = name.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const head = '<?xml version="1.0" encoding="UTF-8"?>\n';
  if (format === "gpx") {
    const tracks = boundary.flatMap((polygon) => polygon.map((ring, i) =>
      `<trk><name>${title}${i ? " (ausgenommen)" : ""}</name><trkseg>${ring.map(([lon, lat]) => `<trkpt lat="${lat}" lon="${lon}"/>`).join("")}</trkseg></trk>`));
    return `${head}<gpx version="1.1" creator="WaidTrack" xmlns="http://www.topografix.com/GPX/1/1">${tracks.join("\n")}</gpx>\n`;
  }
  const polygons = boundary.map((polygon) => `<Polygon>${polygon.map((ring, i) => {
    const side = i ? "innerBoundaryIs" : "outerBoundaryIs";
    return `<${side}><LinearRing><coordinates>${ring.map((p) => p.join(",")).join(" ")}</coordinates></LinearRing></${side}>`;
  }).join("")}</Polygon>`);
  return `${head}<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>${title}</name><Placemark><name>${title}</name><Style><LineStyle><color>ff0f48d9</color><width>3</width></LineStyle><PolyStyle><fill>0</fill></PolyStyle></Style><MultiGeometry>${polygons.join("\n")}</MultiGeometry></Placemark></Document></kml>\n`;
};

const samePoint = (a: LonLat, b: LonLat) => a[0] === b[0] && a[1] === b[1];

/** Ring prüfen, runden und schließen */
const toRing = (points: number[][]): LonLat[] => {
  const ring = points.map(([lon, lat]): LonLat => {
    if (!Number.isFinite(lon) || !Number.isFinite(lat) || Math.abs(lon) > 180 || Math.abs(lat) > 90) {
      throw new Error("Die Koordinaten sind nicht in Längen- und Breitengrad (WGS 84). Bitte die Datei in diesem System exportieren.");
    }
    return [round(lon), round(lat)];
  });
  if (ring.length && !samePoint(ring[0], ring[ring.length - 1])) ring.push([...ring[0]]);
  if (ring.length < 4) throw new Error("Eine Fläche in der Datei hat weniger als drei Punkte");
  return ring;
};

const byTag = (node: Element | Document, name: string): Element[] => [...node.getElementsByTagNameNS("*", name)];

const parseXml = (text: string): Document => {
  const doc = new DOMParser().parseFromString(text, "application/xml");
  if (doc.getElementsByTagName("parsererror").length) throw new Error("Die Datei ist beschädigt");
  return doc;
};

const fromGpx = (doc: Document): Boundary => {
  const points = (el: Element, tag: string) => byTag(el, tag).map((p) => [Number(p.getAttribute("lon") ?? NaN), Number(p.getAttribute("lat") ?? NaN)]);
  // ein Track kann in Segmente zerfallen (GPS-Aussetzer), er bleibt eine Runde um das Revier
  return [...byTag(doc, "trk").map((t) => points(t, "trkpt")), ...byTag(doc, "rte").map((r) => points(r, "rtept"))]
    .filter((p) => p.length > 2)
    .map((p) => [toRing(p)]);
};

const kmlPoints = (el: Element | undefined): number[][] =>
  (byTag(el!, "coordinates")[0]?.textContent ?? "").trim().split(/\s+/).filter(Boolean).map((c) => c.split(",").map(Number));

const fromKml = (doc: Document): Boundary => {
  const polygons = byTag(doc, "Polygon").map((p) =>
    [byTag(p, "outerBoundaryIs")[0] ?? p, ...byTag(p, "innerBoundaryIs")].map((r) => toRing(kmlPoints(r))),
  );
  if (polygons.length) return polygons;
  return byTag(doc, "LineString").map(kmlPoints).filter((p) => p.length > 2).map((p) => [toRing(p)]);
};

interface GeoJson {
  type?: string;
  features?: GeoJson[];
  geometry?: GeoJson | null;
  geometries?: GeoJson[];
  coordinates?: unknown;
}

const fromGeoJson = (g: GeoJson | null | undefined): { areas: Boundary; lines: Boundary } => {
  const areas: Boundary = [];
  const lines: Boundary = [];
  const visit = (n: GeoJson | null | undefined) => {
    n?.features?.forEach(visit);
    n?.geometries?.forEach(visit);
    if (n?.geometry) visit(n.geometry);
    if (n?.type === "Polygon") areas.push((n.coordinates as number[][][]).map(toRing));
    if (n?.type === "MultiPolygon") (n.coordinates as number[][][][]).forEach((p) => areas.push(p.map(toRing)));
    if (n?.type === "LineString" && (n.coordinates as number[][]).length > 2) lines.push([toRing(n.coordinates as number[][])]);
  };
  visit(g);
  return { areas, lines };
};

/** Reviergrenze aus GPX, KML oder GeoJSON lesen; geschlossene Linien gelten als Fläche */
export const parseBoundary = (text: string): Boundary => {
  const start = text.trimStart().replace(/^\uFEFF/, "");
  let result: Boundary;
  if (start.startsWith("PK")) throw new Error("KMZ wird nicht unterstützt – bitte als KML speichern");
  if (start.startsWith("{")) {
    let json: GeoJson;
    try {
      json = JSON.parse(start) as GeoJson;
    } catch {
      throw new Error("Die Datei ist beschädigt");
    }
    const { areas, lines } = fromGeoJson(json);
    result = areas.length ? areas : lines;
  } else if (start.startsWith("<")) {
    const doc = parseXml(start);
    result = doc.documentElement.localName === "gpx" ? fromGpx(doc) : fromKml(doc);
  } else throw new Error("Unbekanntes Format – möglich sind GPX, KML und GeoJSON");
  if (!result.length) throw new Error("In der Datei ist keine Fläche und keine Linie");
  return result;
};
