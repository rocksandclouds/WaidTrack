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
    layer.setStyle({ weight: map.getZoom() < 15 ? 0.6 : 1.5, fillOpacity: added.has(parcel.id) || (inside && !removed.has(parcel.id)) ? 0.4 : 0.02 });

  const toggle = (id: number) => {
    const entry = shown.get(id);
    if (!entry || busy) return;
    // drinnen: abwählen, draußen: dazunehmen; zweites Antippen macht es rückgängig
    const next = new Map(entry.inside ? removed : added);
    if (!next.delete(id)) next.set(id, entry.parcel.ha);
    if (entry.inside) removed = next;
    else added = next;
    paint(entry);
  };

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
  </div>
  {#if base.length}
    <button class="btn btn-sm btn-outline-secondary align-self-start" disabled={busy || missing} onclick={snap}><Icon icon="auto_fix_high" /> Ganze Grenze an Flurstücke anpassen</button>
    <p class="small text-secondary mt-1">Für grob gezeichnete Grenzen: übernimmt alle Flurstücke, die zu mehr als der Hälfte darin liegen.</p>
  {/if}
  <p class="small text-secondary mb-0">Die Flurstücke sind aus der amtlichen Karte errechnet und nicht amtlich. Meist stimmen sie auf den halben Meter, einzelne können falsch sein.</p>
</div>
