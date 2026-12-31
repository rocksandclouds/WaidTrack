<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "../core/api";
  import { formatDateTime } from "../core/format";
  import { toasts } from "../core/toasts.svelte";
  import type { ParcelStatus } from "../core/types";

  let status = $state.raw<ParcelStatus>({ loaded: [], job: null });
  let districts = $state.raw<{ key: string; name: string }[]>([]);
  let key = $state("");
  let timer: ReturnType<typeof setTimeout> | undefined;
  let closed = false;

  const running = $derived(status.job?.step === "download" || status.job?.step === "convert");

  const show = (s: ParcelStatus) => {
    const before = running;
    status = s;
    clearTimeout(timer);
    if (closed) return;
    if (running) timer = setTimeout(refresh, 1000);
    else if (before && s.job?.step === "done") toasts.message(`Flurstücke geladen: ${s.job.name}`);
    else if (before && s.job?.error) toasts.error(s.job.error);
  };
  const refresh = async () => {
    try {
      show(await api.parcelStatus());
    } catch (e) {
      toasts.error(e);
    }
  };

  onMount(() => {
    void refresh();
    api.parcelDistricts().then((d) => (districts = d), toasts.error);
    return () => {
      closed = true;
      clearTimeout(timer);
    };
  });

  const load = async (k: string) => {
    try {
      show(await api.loadParcels(k));
      key = "";
    } catch (e) {
      toasts.error(e);
    }
  };
  const remove = async (k: string, name: string) => {
    if (!confirm(`Flurstücke von „${name}“ löschen? Die Reviergrenze bleibt.`)) return;
    try {
      await api.deleteParcels(k);
      await refresh();
    } catch (e) {
      toasts.error(e);
    }
  };
</script>

<div class="card card-body h-100">
  <h2 class="h6">Flurstücke (Bayern)</h2>
  <p class="small text-secondary">Damit lässt sich die Reviergrenze durch Antippen von Flurstücken anpassen. Je Landkreis werden bis zu 200 MB geladen und auf etwa die Hälfte verkleinert gespeichert. Liegt das Revier an einer Kreisgrenze, den Nachbarkreis dazu laden.</p>
  {#each status.loaded as d (d.key)}
    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <div class="me-auto">{d.name}<span class="d-block small text-secondary">{d.count.toLocaleString("de-DE")} Flurstücke · {Math.round(d.bytes / 1e6)} MB · geladen {formatDateTime(d.loaded_at)}{#if d.outdated}<b class="d-block text-danger">Bitte neu laden: die Art (Wohnen, Hofstelle …) fehlt noch.</b>{/if}</span></div>
      <button class="btn btn-sm btn-outline-secondary" disabled={running} onclick={() => load(d.key)}>Neu laden</button>
      <button class="btn btn-sm btn-outline-danger" disabled={running} onclick={() => remove(d.key, d.name)}>Löschen</button>
    </div>
  {/each}
  {#if running && status.job}
    <p class="mb-1">{status.job.name}: {status.job.step === "download" ? "wird geladen" : "wird umgerechnet"} …</p>
    <div class="progress mb-2" role="progressbar" aria-label="Fortschritt" aria-valuenow={status.job.percent} aria-valuemin="0" aria-valuemax="100"><div class="progress-bar bg-success" style:width="{status.job.percent}%"></div></div>
  {:else}
    {#if status.job?.error}<p class="alert alert-danger py-2 small">{status.job.name}: {status.job.error}</p>{/if}
    <form class="d-flex gap-2" onsubmit={(e) => { e.preventDefault(); void load(key); }}>
      <select class="form-select" aria-label="Landkreis" required bind:value={key}>
        <option value="" disabled>Landkreis wählen</option>
        {#each districts as d (d.key)}<option value={d.key}>{d.name}</option>{/each}
      </select>
      <button class="btn btn-success" disabled={!key}>Laden</button>
    </form>
  {/if}
  <p class="small text-secondary mt-3 mb-0">Quelle: <a href="https://github.com/minonexus/flurstuecksnaeherung-bayern" target="_blank" rel="noopener noreferrer">Flurstücksnäherung Bayern</a> © Minonexus GmbH, CC BY 4.0. Abgeleitet aus Parzellarkarte, 3D-Gebäudemodellen (LoD2) und tatsächlicher Nutzung: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, CC BY 4.0. Hauskoordinaten: © GeoBasis-DE / BKG, CC BY 4.0. Enthält Informationen aus OpenStreetMap, ODbL. Automatisch vektorisiert und genähert, hier vereinfacht; nicht amtlich.</p>
</div>
