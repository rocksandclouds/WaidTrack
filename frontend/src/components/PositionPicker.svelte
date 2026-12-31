<script lang="ts">
  import { onMount } from "svelte";
  import { distance, toPosition } from "../core/geo";
  import { boundaryLayer, createMap, facilityIcon, L } from "../core/map";
  import { toasts } from "../core/toasts.svelte";
  import type { Boundary, Facility, Position } from "../core/types";
  import Icon from "./Icon.svelte";

  let { boundary, facilities, facility, shot = $bindable(), found = $bindable() }: {
    boundary: Boundary | null;
    facilities: Facility[];
    /** Einrichtung, von der geschossen wurde; null = Schussposition frei setzbar */
    facility: Facility | null;
    shot: Position | null;
    found: Position | null;
  } = $props();

  let el: HTMLDivElement;
  let map = $state.raw<L.Map>();
  let target = $state<"found" | "shot">("found");
  let locating = $state(false);

  const mode = $derived(facility ? "found" : target);
  const from = $derived(facility ? { lat: facility.lat, lon: facility.lon } : shot);
  const meters = $derived(from && found ? Math.round(distance(from, found)) : null);

  const set = (p: Position | null) => {
    if (!p) return;
    if (mode === "found") found = p;
    else shot = p;
  };

  onMount(() => {
    const m = createMap(el);
    const resize = new ResizeObserver(() => m.invalidateSize());
    resize.observe(el);
    m.on("click", (e) => {
      const p = e.latlng.wrap();
      byHand = true;
      set(toPosition(p.lat, p.lng));
    });
    if (boundary) boundaryLayer(boundary).addTo(m);
    for (const f of facilities) {
      const name = document.createElement("span");
      name.textContent = f.name;
      L.circleMarker([f.lat, f.lon], { radius: 5, weight: 2, color: "#fff", fillColor: "#39582d", fillOpacity: 1, pmIgnore: true }).bindTooltip(name).addTo(m);
    }
    map = m;
    return () => {
      resize.disconnect();
      m.remove();
    };
  });

  // Kommt ein Punkt von außen (Foto, Einrichtung, Standort), dorthin zoomen. Beim Antippen und Ziehen
  // bleibt der Ausschnitt stehen, außer er ist zu grob, um den Punkt genau zu setzen.
  let framed = false;
  let byHand = false;
  $effect(() => {
    if (!map) return;
    const points = [from, found].filter((p) => p !== null).map((p): L.LatLngTuple => [p.lat, p.lon]);
    if (points.length && (!byHand || map.getZoom() < 13 || !points.every((p) => map!.getBounds().contains(p)))) {
      map.fitBounds(L.latLngBounds(points), { padding: [50, 50], maxZoom: 17 });
    } else if (!framed && boundary) map.fitBounds(boundaryLayer(boundary).getBounds(), { padding: [10, 10] });
    framed = true;
    byHand = false;
  });

  const dot = (label: string, color: string) => L.divIcon({ className: "", iconSize: [30, 30], iconAnchor: [15, 15], html: `<div class="wt-dot" style="background:${color}">${label}</div>` });

  $effect(() => {
    if (!map) return;
    const group = L.layerGroup().addTo(map);
    const pin = (p: Position, icon: L.DivIcon, title: string, move?: (p: Position) => void) => {
      const marker = L.marker([p.lat, p.lon], { icon, title, draggable: Boolean(move), autoPan: true, pmIgnore: true, zIndexOffset: 1000 }).addTo(group);
      marker.on("dragend", () => {
        const ll = marker.getLatLng().wrap();
        const next = toPosition(ll.lat, ll.lng);
        if (!next) return;
        byHand = true;
        move?.(next);
      });
    };
    if (from && found) L.polyline([[from.lat, from.lon], [found.lat, found.lon]], { color: "#fff", weight: 3, dashArray: "6 6", interactive: false, pmIgnore: true }).addTo(group);
    if (facility) pin(facility, facilityIcon(facility.kind, true), facility.name);
    else if (shot) pin(shot, dot("S", "#1c7ed6"), "Schussposition", (p) => (shot = p));
    if (found) pin(found, dot("F", "#c92a2a"), "Fundort", (p) => (found = p));
    return () => group.remove();
  });

  const locate = () => {
    if (!navigator.geolocation) return toasts.error("Dieser Browser kann den Standort nicht bestimmen");
    locating = true;
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        locating = false;
        set(toPosition(coords.latitude, coords.longitude));
      },
      () => {
        locating = false;
        toasts.error("Standort nicht verfügbar – ist die Ortungsfreigabe für den Browser an?");
      },
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };
</script>

<div class="d-flex flex-wrap align-items-center gap-2 mb-2">
  {#if !facility}
    <div class="btn-group" role="group" aria-label="Was setzt das Antippen?">
      <button type="button" class={["btn btn-sm", mode === "found" ? "btn-success" : "btn-outline-secondary"]} aria-pressed={mode === "found"} onclick={() => (target = "found")}>Fundort</button>
      <button type="button" class={["btn btn-sm", mode === "shot" ? "btn-success" : "btn-outline-secondary"]} aria-pressed={mode === "shot"} onclick={() => (target = "shot")}>Schussposition</button>
    </div>
  {/if}
  <button type="button" class="btn btn-sm btn-outline-secondary" disabled={locating} onclick={locate}><Icon icon="my_location" /> Mein Standort</button>
</div>
<div bind:this={el} class="wl-map wt-picker"></div>
<p class="small text-secondary mt-1 mb-0">
  Auf die Karte tippen setzt {mode === "found" ? "den Fundort (F)" : "die Schussposition (S)"}, Punkte lassen sich ziehen.
  {#if meters !== null}<b>{meters.toLocaleString("de-DE")} m</b> zwischen {facility ? facility.name : "Schussposition"} und Fundort.{/if}
</p>
<div class="d-flex flex-wrap gap-3 small">
  {#if found}<button type="button" class="btn btn-sm btn-link p-0" onclick={() => (found = null)}>Fundort entfernen</button>{/if}
  {#if shot && !facility}<button type="button" class="btn btn-sm btn-link p-0" onclick={() => (shot = null)}>Schussposition entfernen</button>{/if}
</div>
