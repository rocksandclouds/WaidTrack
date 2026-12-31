<script lang="ts">
  import { onMount, untrack } from "svelte";
  import FacilityForm, { type FacilityDraft } from "../components/FacilityForm.svelte";
  import FacilityIcon from "../components/FacilityIcon.svelte";
  import Icon from "../components/Icon.svelte";
  import ParcelPicker from "../components/ParcelPicker.svelte";
  import { api } from "../core/api";
  import { FACILITY_KINDS } from "../core/facilities";
  import { areaHa, parseBoundary, toPosition } from "../core/geo";
  import { boundaryLayer, createMap, facilityIcon, L, toLatLngs } from "../core/map";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { Boundary, Facility } from "../core/types";

  let { territoryId }: { territoryId: number } = $props();

  let el: HTMLDivElement;
  let map = $state.raw<L.Map>();
  let boundary = $state.raw<Boundary | null>(null);
  let facilities = $state.raw<Facility[]>([]);
  let loaded = $state(false);
  let selectedId = $state<number | null>(null);
  let draft = $state<FacilityDraft | null>(null);
  let busy = $state(false);
  let locating = $state(false);
  /** Flächen, die gerade bearbeitet werden; null = Grenze nur anzeigen */
  let editing = $state.raw<L.FeatureGroup | null>(null);
  let draftHa = $state(0);
  let drawing = $state(false);
  let removing = $state(false);

  /** Ausgangsgrenze, solange Flurstücke gewählt werden */
  let picking = $state.raw<Boundary | null>(null);

  const selected = $derived(facilities.find((f) => f.id === selectedId) ?? null);
  const ha = (n: number) => `${n.toLocaleString("de-DE", { maximumFractionDigits: n < 100 ? 1 : 0 })} ha`;

  const run = async (fn: () => Promise<void>) => {
    if (busy) return;
    busy = true;
    try {
      await fn();
    } catch (e) {
      toasts.error(e);
    } finally {
      busy = false;
    }
  };

  onMount(() => {
    const m = createMap(el);
    const resize = new ResizeObserver(() => m.invalidateSize());
    resize.observe(el);
    m.on("click", (e) => {
      if (draft) {
        const p = e.latlng.wrap();
        draft.position = toPosition(p.lat, p.lng);
      } else if (!editing) selectedId = null;
    });
    // Namen erst zeigen, wenn genug Platz ist
    const zoom = () => el.classList.toggle("wt-names", m.getZoom() >= 15);
    m.on("zoomend", zoom);
    m.on("pm:create", ({ layer }) => {
      editing?.addLayer(layer);
      startEditing(layer as L.Polygon);
      measure();
    });
    m.on("pm:drawstart", () => (drawing = true));
    m.on("pm:drawend", () => (drawing = false));
    m.on("pm:globalremovalmodetoggled", (e) => (removing = e.enabled));
    m.on("pm:remove", ({ layer }) => {
      editing?.removeLayer(layer);
      measure();
    });
    map = m;
    void load(m);
    return () => {
      resize.disconnect();
      m.remove();
    };
  });

  const load = async (m: L.Map) => {
    try {
      const [t, f] = await Promise.all([api.territory(territoryId), api.facilities(territoryId)]);
      boundary = t.boundary;
      facilities = f;
      loaded = true;
      showAll(m);
    } catch (e) {
      toasts.error(e);
    }
  };

  const showAll = (m: L.Map) => {
    const bounds = L.latLngBounds(facilities.map((f): L.LatLngTuple => [f.lat, f.lon]));
    if (boundary) bounds.extend(boundaryLayer(boundary).getBounds());
    if (bounds.isValid()) m.fitBounds(bounds, { padding: [30, 30], maxZoom: 16 });
  };

  // ---------------------------------------------------------------- Anzeige

  $effect(() => {
    if (!map || !boundary || editing) return;
    const layer = boundaryLayer(boundary).addTo(map);
    return () => layer.remove();
  });

  $effect(() => {
    if (!map) return;
    const group = L.featureGroup().addTo(map);
    const hidden = draft?.id;
    for (const f of facilities) {
      if (f.id === hidden) continue;
      // Tooltip als Element: der Name ist eine freie Eingabe
      const name = document.createElement("span");
      name.textContent = f.name;
      L.marker([f.lat, f.lon], { icon: facilityIcon(f.kind, f.id === selectedId), title: f.name, riseOnHover: true, pmIgnore: true, zIndexOffset: f.id === selectedId ? 1000 : 0 })
        .bindTooltip(name, { permanent: true, direction: "bottom", className: "wt-name" })
        .on("click", () => {
          if (!draft && !editing) selectedId = f.id;
        })
        .addTo(group);
    }
    return () => group.remove();
  });

  const draftKind = $derived(draft?.kind);
  const draftPosition = $derived(draft?.position ?? null);
  $effect(() => {
    if (!map || !draftKind || !draftPosition) return;
    const ll = L.latLng(draftPosition.lat, draftPosition.lon);
    const marker = L.marker(ll, { icon: facilityIcon(draftKind, true), draggable: true, autoPan: true, zIndexOffset: 2000, pmIgnore: true })
      .on("dragend", () => {
        const p = marker.getLatLng().wrap();
        if (draft) draft.position = toPosition(p.lat, p.lng);
      })
      .addTo(map);
    if (!map.getBounds().contains(ll)) map.setView(ll, Math.max(map.getZoom(), 16));
    return () => marker.remove();
  });

  // ---------------------------------------------------------------- Einrichtungen

  const add = () => {
    selectedId = null;
    draft = { id: null, kind: "highseat", name: "", note: "", position: null };
  };
  const edit = (f: Facility) => (draft = { id: f.id, kind: f.kind, name: f.name, note: f.note, position: { lat: f.lat, lon: f.lon } });

  const save = () => run(async () => {
    const d = draft;
    if (!d?.position) return;
    const body = { kind: d.kind, name: d.name, note: d.note, ...d.position };
    const saved = d.id === null ? await api.createFacility(territoryId, body) : await api.updateFacility(territoryId, d.id, body);
    facilities = [...facilities.filter((f) => f.id !== saved.id), saved].sort((a, b) => a.name.localeCompare(b.name, "de"));
    draft = null;
    selectedId = saved.id;
  });

  const remove = () => {
    const d = draft;
    if (!d || d.id === null || !confirm(`„${d.name}“ löschen?`)) return;
    void run(async () => {
      await api.deleteFacility(territoryId, d.id!);
      facilities = facilities.filter((f) => f.id !== d.id);
      draft = null;
      selectedId = null;
    });
  };

  const show = (f: Facility) => {
    selectedId = f.id;
    map?.setView([f.lat, f.lon], Math.max(map.getZoom(), 16));
    el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };

  let me: L.LayerGroup | undefined;
  const locate = () => {
    if (!navigator.geolocation) return toasts.error("Dieser Browser kann den Standort nicht bestimmen");
    locating = true;
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        locating = false;
        const ll = L.latLng(coords.latitude, coords.longitude);
        me?.remove();
        me = L.layerGroup([
          L.circle(ll, { radius: coords.accuracy, weight: 1, color: "#1c7ed6", fillOpacity: 0.12, interactive: false, pmIgnore: true }),
          L.circleMarker(ll, { radius: 7, weight: 3, color: "#fff", fillColor: "#1c7ed6", fillOpacity: 1, interactive: false, pmIgnore: true }),
        ]).addTo(map!);
        if (draft) draft.position = toPosition(coords.latitude, coords.longitude);
        map!.setView(ll, Math.max(map!.getZoom(), 16));
      },
      () => {
        locating = false;
        toasts.error("Standort nicht verfügbar – ist die Ortungsfreigabe für den Browser an?");
      },
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  // ---------------------------------------------------------------- Reviergrenze

  const EDIT_STYLE: L.PathOptions = { color: "#d9480f", weight: 3, fillOpacity: 0.12 };

  const startEditing = (layer: L.Polygon) => {
    layer.setStyle(EDIT_STYLE);
    // große Importe: nur die Punkte in der Nähe des Zeigers anfassbar machen, sonst ruckelt das Handy
    layer.pm.enable({ allowSelfIntersection: false, limitMarkersToCount: 150 });
    layer.on("pm:edit pm:markerdragend pm:vertexremoved pm:vertexadded", measure);
  };

  /** Flächen der Bearbeitung als Koordinaten */
  const drawn = (): Boundary => {
    const result: Boundary = [];
    editing?.eachLayer((layer) => {
      const { geometry } = (layer as L.Polygon).toGeoJSON(6);
      if (geometry.type === "Polygon") result.push(geometry.coordinates as Boundary[number]);
      else result.push(...(geometry.coordinates as Boundary));
    });
    return result.filter((p) => p.length && p[0].length >= 4);
  };
  const measure = () => (draftHa = areaHa(drawn()));

  const fill = (b: Boundary | null) => {
    editing!.clearLayers();
    for (const polygon of b ?? []) {
      const layer = L.polygon(toLatLngs(polygon), EDIT_STYLE);
      editing!.addLayer(layer);
      startEditing(layer);
    }
    measure();
  };

  const editBoundary = () => {
    selectedId = null;
    editing = L.featureGroup().addTo(map!);
    fill(untrack(() => boundary));
    if (!boundary) draw();
  };
  const stopModes = () => {
    map?.pm.disableDraw();
    if (map?.pm.globalRemovalModeEnabled()) map.pm.disableGlobalRemovalMode();
  };
  const closeEditor = () => {
    stopModes();
    picking = null;
    editing?.remove();
    editing = null;
  };
  const draw = () => {
    if (drawing) return map?.pm.disableDraw();
    stopModes();
    map?.pm.enableDraw("Polygon", { allowSelfIntersection: false, snapDistance: 15, templineStyle: EDIT_STYLE, hintlineStyle: { ...EDIT_STYLE, dashArray: "5 5" }, pathOptions: EDIT_STYLE });
  };
  const toggleRemoval = () => {
    map?.pm.disableDraw();
    map?.pm.toggleGlobalRemovalMode();
  };

  const pickParcels = () => {
    stopModes();
    const start = drawn();
    editing!.clearLayers();
    picking = start;
  };
  const endPicking = (result: Boundary) => {
    picking = null;
    fill(result);
  };

  const importFile = async (e: Event) => {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    try {
      const parsed = parseBoundary(await file.text());
      stopModes();
      fill(parsed);
      map!.fitBounds(editing!.getBounds(), { padding: [30, 30] });
      toasts.message(`${parsed.length === 1 ? "Eine Fläche" : `${parsed.length} Flächen`} gelesen – bitte prüfen und speichern`);
    } catch (err) {
      toasts.error(err);
    }
  };

  const saveBoundary = () => {
    const next = drawn();
    if (!next.length && boundary && !confirm("Reviergrenze entfernen?")) return;
    void run(async () => {
      boundary = (await api.saveBoundary(territoryId, next.length ? next : null)).boundary;
      closeEditor();
      toasts.message("Reviergrenze gespeichert");
    });
  };
</script>

<div class="wt-map-page">
  <div class="wt-map-box">
    <div bind:this={el} class="wl-map wt-map"></div>
    <button class="btn btn-outline-secondary wt-locate" title="Mein Standort" aria-label="Mein Standort" disabled={locating} onclick={locate}><Icon icon="my_location" /></button>
  </div>

  <div class="wt-panel">
    {#if picking && map}
      <ParcelPicker {map} {territoryId} start={picking} ondone={endPicking} oncancel={() => endPicking(picking!)} />
    {:else if editing}
      <div class="card card-body">
        <h2 class="h6">Reviergrenze bearbeiten</h2>
        <p class="small text-secondary">{drawing ? "Punkte entlang der Grenze antippen, zum Schließen den ersten Punkt antippen." : removing ? "Die Fläche antippen, die weg soll." : "Punkte ziehen; die kleinen Punkte dazwischen fügen neue ein. Rechtsklick oder langes Drücken löscht einen Punkt."}</p>
        <div class="d-flex flex-wrap gap-2 mb-3">
          <button class={["btn", drawing ? "btn-success" : "btn-outline-secondary"]} onclick={draw}><Icon icon="draw" /> {drawing ? "Zeichnen beenden" : "Fläche zeichnen"}</button>
          <label class="btn btn-outline-secondary mb-0"><Icon icon="upload_file" /> Aus Datei<input type="file" class="visually-hidden" accept=".gpx,.kml,.geojson,.json,application/gpx+xml,application/vnd.google-earth.kml+xml,application/geo+json" onchange={importFile} /></label>
          <button class="btn btn-outline-secondary" onclick={pickParcels}><Icon icon="grid_on" /> Flurstücke wählen</button>
          <button class={["btn", removing ? "btn-danger" : "btn-outline-secondary"]} onclick={toggleRemoval}><Icon icon="delete" /> Fläche löschen</button>
        </div>
        <p class="small text-secondary">Datei: GPX, KML oder GeoJSON; ersetzt die Flächen auf der Karte. Als Hilfe beim Zeichnen lassen sich über das Ebenen-Symbol Flurstücke und Gemarkungen einblenden.</p>
        <p>Größe: <b>{ha(draftHa)}</b></p>
        <div class="d-flex gap-2">
          <button class="btn btn-success" disabled={busy || drawing} onclick={saveBoundary}>Speichern</button>
          <button class="btn btn-outline-secondary" onclick={closeEditor}>Abbrechen</button>
        </div>
      </div>
    {:else if draft}
      <FacilityForm bind:draft {busy} {locating} onLocate={locate} onSave={save} onCancel={() => (draft = null)} onDelete={remove} />
    {:else}
      {#if selected}
        <div class="card card-body mb-3">
          <div class="d-flex align-items-start gap-2">
            <FacilityIcon kind={selected.kind} />
            <div class="me-auto"><h2 class="h6 mb-0">{selected.name}</h2><span class="small text-secondary">{FACILITY_KINDS[selected.kind].label}</span></div>
            <button class="btn btn-sm btn-outline-secondary" aria-label="Schließen" onclick={() => (selectedId = null)}><Icon icon="close" /></button>
          </div>
          {#if selected.note}<p class="mt-2 mb-0 wt-note">{selected.note}</p>{/if}
          <div class="d-flex flex-wrap gap-2 mt-3">
            <a class="btn btn-sm btn-outline-secondary" target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/dir/?api=1&destination={selected.lat},{selected.lon}"><Icon icon="directions" /> Route</a>
            {#if session.can("facilities.edit")}<button class="btn btn-sm btn-outline-secondary" onclick={() => edit(selected)}><Icon icon="edit" /> Bearbeiten</button>{/if}
          </div>
        </div>
      {/if}
      <div class="d-flex flex-wrap gap-2 mb-3">
        {#if session.can("facilities.edit")}<button class="btn btn-success" disabled={!loaded} onclick={add}><Icon icon="add_location_alt" /> Einrichtung</button>{/if}
        {#if session.can("territory.edit")}<button class="btn btn-outline-secondary" disabled={!loaded} onclick={editBoundary}><Icon icon="polyline" /> {boundary ? "Grenze bearbeiten" : "Grenze anlegen"}</button>{/if}
      </div>
      {#if loaded}
        <p class="small text-secondary mb-2">{session.territory?.name}{boundary ? ` · ${ha(areaHa(boundary))}` : ""} · {facilities.length} {facilities.length === 1 ? "Einrichtung" : "Einrichtungen"}</p>
        <div class="list-group">
          {#each facilities as f (f.id)}
            <button class={["list-group-item list-group-item-action d-flex align-items-center gap-2", { "list-group-item-success": f.id === selectedId }]} onclick={() => show(f)}>
              <FacilityIcon kind={f.kind} /><span>{f.name}<span class="d-block small text-secondary">{FACILITY_KINDS[f.kind].label}</span></span>
            </button>
          {/each}
        </div>
      {/if}
    {/if}
  </div>
</div>
