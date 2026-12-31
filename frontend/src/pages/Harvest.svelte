<script lang="ts">
  import { onMount } from "svelte";
  import HarvestForm from "../components/HarvestForm.svelte";
  import HarvestShares from "../components/HarvestShares.svelte";
  import Icon from "../components/Icon.svelte";
  import PhotoViewer from "../components/PhotoViewer.svelte";
  import { api, photoUrl } from "../core/api";
  import { byYear, formatDay, harvestTitle, kgText } from "../core/harvest";
  import { router } from "../core/router.svelte";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { Boundary, Facility, Harvest } from "../core/types";

  let { territoryId }: { territoryId: number } = $props();

  let rows = $state.raw<Harvest[]>([]);
  let facilities = $state.raw<Facility[]>([]);
  let boundary = $state.raw<Boundary | null>(null);
  let loaded = $state(false);
  /** Strecke dieser Person; null = alle sichtbaren */
  let owner = $state<number | null>(null);
  let openId = $state<number | null>(null);
  let editing = $state.raw<Harvest | "new" | null>(null);
  let sharing = $state(false);
  let viewer = $state.raw<{ urls: string[]; start: number } | null>(null);

  const me = $derived(session.user?.id);
  const owners = $derived([...new Map(rows.map((r) => [r.owner_id, r.owner_name]))].sort((a, b) => a[1].localeCompare(b[1], "de")));
  const years = $derived(byYear(owner === null ? rows : rows.filter((r) => r.owner_id === owner)));
  const place = (r: Harvest) => facilities.find((f) => f.id === r.facility_id)?.name ?? r.place;

  const order = (list: Harvest[]) => list.sort((a, b) => b.harvested_on.localeCompare(a.harvested_on) || b.id - a.id);
  onMount(async () => {
    try {
      const [h, f, t] = await Promise.all([api.harvest(territoryId), api.facilities(territoryId), api.territory(territoryId)]);
      rows = h;
      facilities = f;
      boundary = t.boundary;
      loaded = true;
      const wanted = Number(router.query.get("stueck"));
      if (h.some((r) => r.id === wanted)) {
        openId = wanted;
        setTimeout(() => document.getElementById(`stueck-${wanted}`)?.scrollIntoView({ block: "center" }));
      }
    } catch (e) {
      toasts.error(e);
    }
  });

  const saved = (h: Harvest) => {
    rows = order([...rows.filter((r) => r.id !== h.id), h]);
    editing = null;
    openId = h.id;
  };
  const edit = (h: Harvest | "new") => {
    editing = h;
    sharing = false;
    scrollTo({ top: 0 });
  };
</script>

<div class="wt-column">
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <h1 class="h4 mb-0 me-auto">Strecke</h1>
    {#if session.can("harvest.record")}
      <button class="btn btn-outline-secondary" onclick={() => (sharing = !sharing)}><Icon icon="group" /> Freigabe</button>
      <button class="btn btn-success" disabled={!loaded} onclick={() => edit("new")}><Icon icon="add" /> Stück</button>
    {/if}
  </div>
  {#if sharing}<HarvestShares {territoryId} onclose={() => (sharing = false)} />{/if}
  {#if editing}
    {#key editing}
      <HarvestForm {territoryId} {facilities} {boundary} entry={editing === "new" ? null : editing} onsaved={saved} ondeleted={(id) => { rows = rows.filter((r) => r.id !== id); editing = null; }} oncancel={() => (editing = null)} />
    {/key}
  {/if}
  {#if owners.length > 1}
    <select class="form-select mb-3" aria-label="Wessen Strecke?" bind:value={owner}>
      <option value={null}>alle sichtbaren Strecken</option>
      {#each owners as [id, name] (id)}<option value={id}>{id === me ? "meine Strecke" : name}</option>{/each}
    </select>
  {/if}
  {#each years as y (y.year)}
    <h2 class="h6 mt-3 mb-1">Jagdjahr {y.year}</h2>
    <p class="small text-secondary mb-2">{y.rows.length} {y.rows.length === 1 ? "Stück" : "Stücke"}: {y.summary}</p>
    <div class="card">
      {#each y.rows as r (r.id)}
        <div class="wt-harvest" id="stueck-{r.id}">
          <button class="wt-harvest-row" aria-expanded={openId === r.id} onclick={() => (openId = openId === r.id ? null : r.id)}>
            {#if r.photos.length}<img src={photoUrl(territoryId, r.photos[0].id, true)} alt="" loading="lazy" />{:else}<span class="wt-nophoto"><Icon icon="photo_camera" /></span>{/if}
            <span class="flex-grow-1">
              <span class="d-block">{harvestTitle(r)} {#if r.private}<Icon icon="lock" /><span class="visually-hidden">nicht freigegeben</span>{/if}</span>
              <span class="d-block small text-secondary">{[formatDay(r.harvested_on), r.harvested_at, place(r), r.dressed_weight_g ? `${kgText(r.dressed_weight_g)}\u00a0kg` : ""].filter(Boolean).join(" · ")}</span>
              {#if r.owner_id !== me}<span class="d-block small text-secondary"><Icon icon="person" /> {r.owner_name}</span>{/if}
            </span>
          </button>
          {#if openId === r.id}
            <div class="px-3 pb-3">
              {#if r.photos.length}
                <div class="wt-photos mb-2">
                  {#each r.photos as p, i (p.id)}<button aria-label="Foto {i + 1} groß anzeigen" onclick={() => (viewer = { urls: r.photos.map((x) => photoUrl(territoryId, x.id)), start: i })}><img src={photoUrl(territoryId, p.id, true)} alt="" /></button>{/each}
                </div>
              {/if}
              {#if r.hunter}<div class="small">Erleger: {r.hunter}</div>{/if}
              {#if r.note}<div class="small wt-note">{r.note}</div>{/if}
              <div class="d-flex flex-wrap gap-2 mt-2">
                {#if r.lat !== null || r.shot_lat !== null}<a class="btn btn-sm btn-outline-secondary" href="#/?stueck={r.id}"><Icon icon="map" /> Auf der Karte</a>{/if}
                {#if r.owner_id === me && session.can("harvest.record")}<button class="btn btn-sm btn-outline-secondary" onclick={() => edit(r)}><Icon icon="edit" /> Bearbeiten</button>{/if}
              </div>
            </div>
          {/if}
        </div>
      {/each}
    </div>
  {:else}{#if loaded && !editing}<p class="text-secondary">{session.can("harvest.record") ? "Noch keine Stücke eingetragen." : "Für dich ist noch keine Strecke freigegeben."}</p>{/if}{/each}
</div>
{#if viewer}<PhotoViewer {...viewer} onclose={() => (viewer = null)} />{/if}
