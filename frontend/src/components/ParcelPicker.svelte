<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "../core/api";
  import { areaHa, pointInBoundary } from "../core/geo";
  import { boundaryLayer, L, toLatLngs } from "../core/map";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { Boundary, Parcel } from "../core/types";
  import Icon from "./Icon.svelte";

  let { map, territoryId, start, ondone, oncancel }: {
    map: L.Map;
    territoryId: number;
    /** Grenze, von der aus gewählt wird */
    start: Boundary;
    ondone: (boundary: Boundary) => void;
    oncancel: () => void;
  } = $props();

  const MIN_ZOOM = 13;
  const SOURCE = 'Flurstücke: Näherung &copy; <a href="https://github.com/minonexus/flurstuecksnaeherung-bayern">Minonexus GmbH</a>, Bayerische Vermessungsverwaltung (CC BY 4.0), nicht amtlich';
  const STYLE: L.PathOptions = { color: "#e8590c", weight: 1.5, opacity: 0.9, fillColor: "#f76707" };

  // die Komponente wird für jede Auswahl neu erzeugt
  // svelte-ignore state_referenced_locally
  let base = $state.raw(start);
  /** angetippte Flurstücke (id → ha), bleiben beim Verschieben der Karte erhalten */
  let added = $state.raw(new Map<number, number>());
  let removed = $state.raw(new Map<number, number>());
  /** Zustände vor den letzten Änderungen, für „Rückgängig“ */
  let history = $state.raw<{ added: Map<number, number>; removed: Map<number, number> }[]>([]);
  /** Rechteck aufziehen: Flurstücke dazunehmen oder herausnehmen; null = Karte verschieben */
  let box = $state<"add" | "remove" | null>(null);
  let hint = $state("");
  let missing = $state(false);
  let busy = $state(false);

  const renderer = L.canvas({ padding: 0.3, tolerance: 0 });
  const group = L.featureGroup();
  const shown = new Map<number, { parcel: Parcel; layer: L.Polygon; inside: boolean }>();
  let request = 0;

  const sum = (m: Map<number, number>) => [...m.values()].reduce((a, b) => a + b, 0);
  const changed = $derived(added.size + removed.size > 0);
  const size = $derived(Math.max(0, areaHa(base) + sum(added) - sum(removed)));

  const paint = ({ parcel, layer, inside }: { parcel: Parcel; layer: L.Polygon; inside: boolean }) =>
    layer.setStyle({ weight: map.getZoom() < 15 ? 0.6 : 1.5, fillOpacity: selected(parcel.id, inside) ? 0.4 : 0.02 });

  const selected = (id: number, inside: boolean) => added.has(id) || (inside && !removed.has(id));

  /** Flurstücke ins Revier nehmen (want) oder herausnehmen */
  const choose = (ids: number[], want: boolean) => {
    const plus = new Map(added);
    const minus = new Map(removed);
    let changes = 0;
    for (const id of ids) {
      const entry = shown.get(id);
      if (!entry || selected(id, entry.inside) === want) continue;
      changes++;
      // nur Abweichungen von der Grenze merken
      if (entry.inside) want ? minus.delete(id) : minus.set(id, entry.parcel.ha);
      else want ? plus.set(id, entry.parcel.ha) : plus.delete(id);
    }
    if (!changes) return;
    history = [...history.slice(-49), { added, removed }];
    added = plus;
    removed = minus;
    shown.forEach(paint);
  };

  const undo = () => {
    const last = history.at(-1);
    if (!last) return;
    history = history.slice(0, -1);
    ({ added, removed } = last);
    shown.forEach(paint);
  };

  /** das Aufziehen endet mit einem Klick auf der Karte, der kein Flurstück umschalten soll */
  let dragged = false;
  const toggle = (id: number) => {
    const entry = shown.get(id);
    if (entry && !busy && !dragged) choose([id], !selected(id, entry.inside));
  };

  $effect(() => {
    const mode = box;
    if (!mode) return;
    const el = map.getContainer();
    let from: L.Point | null = null;
    let pointer = -1;
    let rectangle: L.Rectangle | undefined;
    const stop = () => {
      rectangle?.remove();
      rectangle = undefined;
      from = null;
    };
    const down = (e: PointerEvent) => {
      // zweiter Finger: zoomen statt aufziehen
      if (from) return stop();
      if (!e.isPrimary || e.button !== 0 || (e.target as Element).closest(".leaflet-control")) return;
      dragged = false;
      from = map.mouseEventToContainerPoint(e);
      pointer = e.pointerId;
    };
    const move = (e: PointerEvent) => {
      if (!from || e.pointerId !== pointer) return;
      const to = map.mouseEventToContainerPoint(e);
      if (!rectangle && from.distanceTo(to) < 6) return;
      dragged = true;
      const bounds = L.latLngBounds(map.containerPointToLatLng(from), map.containerPointToLatLng(to));
      if (rectangle) rectangle.setBounds(bounds);
      else rectangle = L.rectangle(bounds, { color: mode === "add" ? "#2f9e44" : "#c92a2a", weight: 2, dashArray: "6 4", fillOpacity: 0.15, interactive: false, pmIgnore: true }).addTo(map);
    };
    const up = (e: PointerEvent) => {
      if (e.pointerId !== pointer) return;
      const bounds = rectangle?.getBounds();
      stop();
      if (!bounds || busy) return;
      const ids = [...shown.values()].filter(({ parcel: { point: [lon, lat] } }) => bounds.contains([lat, lon])).map(({ parcel }) => parcel.id);
      choose(ids, mode === "add");
    };
    map.dragging.disable();
    map.boxZoom.disable();
    el.classList.add("wt-boxing");
    el.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", stop);
    return () => {
      stop();
      dragged = false;
      el.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", stop);
      el.classList.remove("wt-boxing");
      map.dragging.enable();
      map.boxZoom.enable();
    };
  });

  const clear = () => {
    group.clearLayers();
    shown.clear();
  };

  const load = async () => {
    const mine = ++request;
    missing = false;
    if (map.getZoom() < MIN_ZOOM) {
      clear();
      hint = "Bitte näher heranzoomen, dann erscheinen die Flurstücke.";
      return;
    }
    try {
      const parcels = await api.parcels(territoryId, map.getBounds());
      if (mine !== request) return;
      const ids = new Set(parcels.map((p) => p.id));
      for (const [id, { layer }] of shown) {
        if (ids.has(id)) continue;
        group.removeLayer(layer);
        shown.delete(id);
      }
      for (const parcel of parcels) {
        const old = shown.get(parcel.id);
        if (old) {
          paint(old);
          continue;
        }
        const layer = L.polygon(parcel.shape.map(toLatLngs), { ...STYLE, renderer, pmIgnore: true });
        const entry = { parcel, layer, inside: pointInBoundary(parcel.point, base) };
        layer.on("click", () => toggle(parcel.id));
        shown.set(parcel.id, entry);
        paint(entry);
        group.addLayer(layer);
      }
      hint = "";
      missing = !parcels.length;
    } catch (e) {
      if (mine !== request) return;
      clear();
      hint = e instanceof Error ? e.message : String(e);
    }
  };

  onMount(() => {
    group.addTo(map);
    map.attributionControl.addAttribution(SOURCE);
    map.on("moveend", load);
    void load();
    return () => {
      request++;
      map.off("moveend", load);
      map.attributionControl.removeAttribution(SOURCE);
      group.remove();
      renderer.remove();
    };
  });

  $effect(() => {
    const layer = boundaryLayer(base).addTo(map);
    return () => layer.remove();
  });

  const merge = async (snap: boolean): Promise<Boundary | null> => {
    busy = true;
    try {
      return (await api.mergeParcels(territoryId, { boundary: base.length ? base : null, add: [...added.keys()], remove: [...removed.keys()], snap })) ?? [];
    } catch (e) {
      toasts.error(e);
      return null;
    } finally {
      busy = false;
    }
  };

  const done = async () => {
    const result = changed ? await merge(false) : base;
    if (result) ondone(result);
  };

  const snap = async () => {
    const result = await merge(true);
    if (!result) return;
    base = result;
    history = [];
    added = new Map();
    removed = new Map();
    for (const entry of shown.values()) {
      entry.inside = pointInBoundary(entry.parcel.point, base);
      paint(entry);
    }
    toasts.message("Die Grenze folgt jetzt den Flurstücken");
  };
</script>

<div class="card card-body">
  <h2 class="h6">Flurstücke wählen</h2>
  <p class="small text-secondary">Antippen nimmt ein Flurstück dazu oder heraus. Orange gefüllt = gehört zum Revier.</p>
  <div class="btn-group mb-2" role="group" aria-label="Werkzeug">
    <button class={["btn btn-sm", box === null ? "btn-success" : "btn-outline-secondary"]} aria-pressed={box === null} onclick={() => (box = null)}>Einzeln</button>
    <button class={["btn btn-sm", box === "add" ? "btn-success" : "btn-outline-secondary"]} aria-pressed={box === "add"} onclick={() => (box = "add")}>Rechteck dazu</button>
    <button class={["btn btn-sm", box === "remove" ? "btn-danger" : "btn-outline-secondary"]} aria-pressed={box === "remove"} onclick={() => (box = "remove")}>Rechteck heraus</button>
  </div>
  {#if box}<p class="small text-secondary">Rechteck auf der Karte aufziehen. Es zählen Flurstücke, deren Mitte darin liegt; einzelne lassen sich weiter antippen. Zum Verschieben der Karte auf „Einzeln“ wechseln.</p>{/if}
  {#if hint}<p class="alert alert-info py-2 small">{hint}</p>{/if}
  {#if missing}
    <p class="alert alert-warning py-2 small">
      Für diesen Ausschnitt sind keine Flurstücke geladen.
      {#if session.user?.is_admin}Unter <a href="#/verwaltung/system">Verwaltung → Einstellungen</a> lässt sich der Landkreis laden.{:else}Ein Administrator kann den Landkreis laden.{/if}
    </p>
  {/if}
  <p class="mb-2">Größe: <b>{changed ? "ca. " : ""}{size.toLocaleString("de-DE", { maximumFractionDigits: size < 100 ? 1 : 0 })} ha</b>
    {#if changed}<span class="small text-secondary d-block">{added.size} dazu, {removed.size} heraus</span>{/if}</p>
  <div class="d-flex flex-wrap gap-2 mb-3">
    <button class="btn btn-success" disabled={busy} onclick={done}>Übernehmen</button>
    <button class="btn btn-outline-secondary" disabled={busy} onclick={oncancel}>Zurück</button>
    <button class="btn btn-outline-secondary" disabled={busy || !history.length} onclick={undo}><Icon icon="undo" /> Rückgängig</button>
  </div>
  {#if base.length}
    <button class="btn btn-sm btn-outline-secondary align-self-start" disabled={busy || missing} onclick={snap}><Icon icon="auto_fix_high" /> Ganze Grenze an Flurstücke anpassen</button>
    <p class="small text-secondary mt-1">Für grob gezeichnete Grenzen: übernimmt alle Flurstücke, die zu mehr als der Hälfte darin liegen.</p>
  {/if}
  <p class="small text-secondary mb-0">Die Flurstücke sind aus der amtlichen Karte errechnet und nicht amtlich. Meist stimmen sie auf den halben Meter, einzelne können falsch sein.</p>
</div>
