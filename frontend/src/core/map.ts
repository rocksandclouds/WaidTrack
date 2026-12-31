import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "@geoman-io/leaflet-geoman-free";
import "@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css";
import { FACILITY_KINDS, facilitySvg } from "./facilities";
import type { Boundary, FacilityKind } from "./types";
import { type Rating, RATINGS } from "./wind";

export { L };

const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
const BVV = '<a href="https://www.geodaten.bayern.de">Bayerische Vermessungsverwaltung</a> (CC BY 4.0)';
const BAYERN: L.LatLngBoundsExpression = [[47.2, 8.9], [50.6, 13.9]];

// Neue Server auch in waidtrack/web/middleware.py (CSP, TILES) eintragen
const baseLayers = (): Record<string, L.TileLayer> => ({
  // außerhalb Bayerns nur weiße Kacheln
  "Luftbild Bayern": L.tileLayer("https://wmtsod{s}.bayernwolke.de/wmts/by_dop/smerc/{z}/{x}/{y}", {
    subdomains: "123456789", maxZoom: 20, maxNativeZoom: 19, bounds: BAYERN, attribution: `Luftbild: ${BVV}`,
  }),
  "Luftbild weltweit": L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 20, maxNativeZoom: 18, attribution: "Luftbild: Esri, Vantor, Earthstar Geographics, GIS User Community",
  }),
  Karte: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 20, maxNativeZoom: 19, attribution: OSM }),
  Gelände: L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
    maxZoom: 20, maxNativeZoom: 17,
    attribution: `${OSM}, SRTM | &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)`,
  }),
});

const overlays = (): Record<string, L.TileLayer> => {
  const wms = (service: string, layers: string, minZoom: number) =>
    L.tileLayer.wms(`https://geoservices.bayern.de/od/wms/alkis/v1/${service}`, {
      layers, format: "image/png", transparent: true, minZoom, maxZoom: 20, bounds: BAYERN, attribution: `Kataster: ${BVV}`,
    });
  return {
    // Flurstücke liefert der Dienst erst bei großem Maßstab
    "Flurstücke (Bayern, ab Zoom 16)": wms("parzellarkarte", "by_alkis_parzellarkarte_umr_gelb", 16),
    "Gemarkungen (Bayern)": wms("verwaltungsgrenzen", "by_alkis_gmkg_komplett", 12),
  };
};

const KEY = "waidtrack.map";
interface Stored {
  base?: string;
  overlays?: string[];
}
const load = (): Stored => {
  try {
    return (JSON.parse(localStorage.getItem(KEY) ?? "{}") as Stored | null) ?? {};
  } catch {
    return {};
  }
};

export const createMap = (el: HTMLElement): L.Map => {
  const map = L.map(el, { center: [49, 11.4], zoom: 7, zoomControl: false });
  L.control.zoom({ position: "topleft", zoomInTitle: "Vergrößern", zoomOutTitle: "Verkleinern" }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  const base = baseLayers();
  const over = overlays();
  const stored = load();
  (base[stored.base ?? ""] ?? base["Luftbild Bayern"]).addTo(map);
  for (const name of stored.overlays ?? []) over[name]?.addTo(map);
  L.control.layers(base, over, { collapsed: true }).addTo(map);
  map.on("baselayerchange overlayadd overlayremove", () => {
    const active = (layers: Record<string, L.Layer>) => Object.keys(layers).filter((k) => map.hasLayer(layers[k]));
    try {
      localStorage.setItem(KEY, JSON.stringify({ base: active(base)[0], overlays: active(over) }));
    } catch {
      /* ignorieren */
    }
  });
  map.pm.setLang("de");
  return map;
};

export const toLatLngs = (polygon: Boundary[number]): L.LatLngExpression[][] =>
  polygon.map((ring) => ring.map(([lon, lat]): L.LatLngTuple => [lat, lon]));

/** Reviergrenze: heller Saum, damit sie auf Luftbild und Karte zu sehen ist */
export const boundaryLayer = (boundary: Boundary): L.FeatureGroup => {
  const latLngs = boundary.map(toLatLngs);
  return L.featureGroup([
    L.polygon(latLngs, { color: "#fff", weight: 6, opacity: 0.75, fill: false, interactive: false, pmIgnore: true }),
    L.polygon(latLngs, { color: "#d9480f", weight: 3, fill: false, interactive: false, pmIgnore: true }),
  ]);
};

/** Pin einer Einrichtung; die Spitze zeigt auf die Position */
export const facilityIcon = (kind: FacilityKind, selected = false, tasks = 0, rating?: Rating): L.DivIcon => {
  const el = document.createElement("div");
  el.className = `wt-pin wt-${FACILITY_KINDS[kind].group}${selected ? " selected" : ""}`;
  // nur feste Zeichnungen aus facilities.ts, keine Eingaben
  el.innerHTML = facilitySvg(kind);
  if (rating) {
    el.classList.add(`wt-rate-${rating}`);
    const sign = document.createElement("span");
    sign.className = "wt-sign";
    sign.textContent = RATINGS[rating].sign;
    sign.title = `Wind: ${RATINGS[rating].label}`;
    el.append(sign);
  }
  if (tasks) {
    const badge = document.createElement("span");
    badge.className = "wt-badge";
    badge.textContent = String(tasks);
    badge.title = tasks === 1 ? "1 offene Aufgabe" : `${tasks} offene Aufgaben`;
    el.append(badge);
  }
  return L.divIcon({ html: el, className: "", iconSize: [38, 46], iconAnchor: [19, 46], tooltipAnchor: [0, 2] });
};
