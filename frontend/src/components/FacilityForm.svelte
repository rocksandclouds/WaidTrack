<script lang="ts">
  import { FACILITY_KIND_KEYS, FACILITY_KINDS } from "../core/facilities";
  import type { FacilityKind } from "../core/types";
  import FacilityIcon from "./FacilityIcon.svelte";
  import { isStand, SECTORS } from "../core/wind";
  import Icon from "./Icon.svelte";
  import WindRose from "./WindRose.svelte";

  export interface FacilityDraft {
    id: number | null;
    kind: FacilityKind;
    name: string;
    note: string;
    no_go: number[];
    /** null = noch nicht auf der Karte gesetzt */
    position: { lat: number; lon: number } | null;
  }

  interface Props {
    draft: FacilityDraft;
    busy: boolean;
    locating: boolean;
    onLocate: () => void;
    onSave: () => void;
    onCancel: () => void;
    onDelete: () => void;
  }
  let { draft = $bindable(), busy, locating, onLocate, onSave, onCancel, onDelete }: Props = $props();
</script>

<form class="card card-body" onsubmit={(e) => { e.preventDefault(); onSave(); }}>
  <h2 class="h6">{draft.id === null ? "Neue Einrichtung" : "Einrichtung bearbeiten"}</h2>
  <div class="wt-kinds mb-3" role="group" aria-label="Art">
    {#each FACILITY_KIND_KEYS as k (k)}
      <button type="button" class={["btn", draft.kind === k ? "btn-success" : "btn-outline-secondary"]} aria-pressed={draft.kind === k} onclick={() => (draft.kind = k)}>
        <FacilityIcon kind={k} /><span>{FACILITY_KINDS[k].label}</span>
      </button>
    {/each}
  </div>
  <label class="form-label" for="fa-name">Name</label>
  <input id="fa-name" class="form-control mb-3" maxlength="100" autocomplete="off" placeholder="z. B. Eichenkanzel" required bind:value={draft.name} />
  <label class="form-label" for="fa-note">Notiz</label>
  <textarea id="fa-note" class="form-control mb-3" rows="2" maxlength="2000" bind:value={draft.note}></textarea>
  {#if isStand(draft.kind)}
    <fieldset class="mb-3">
      <legend class="form-label fs-6 mb-1">No-Go-Wind</legend>
      <p class="small text-secondary mb-2">Richtungen antippen, <b>aus denen</b> der Wind nicht kommen darf. Auf der Karte ist rot, wohin deine Witterung dann zieht.</p>
      <WindRose bind:value={draft.no_go} />
      <p class="small text-center mb-0">{draft.no_go.length ? `Nicht bei Wind aus ${draft.no_go.map((s) => SECTORS[s]).join(", ")}` : "Noch keine Richtung gewählt"}</p>
    </fieldset>
  {/if}
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <span class="small text-secondary me-auto">{draft.position ? "Pin ziehen oder auf die Karte tippen, um ihn zu verschieben." : "Auf die Karte tippen, um die Einrichtung zu setzen."}</span>
    <button type="button" class="btn btn-sm btn-outline-secondary" disabled={locating} onclick={onLocate}><Icon icon="my_location" /> Mein Standort</button>
  </div>
  <div class="d-flex gap-2">
    <button class="btn btn-success" disabled={busy || !draft.position}>Speichern</button>
    <button type="button" class="btn btn-outline-secondary" onclick={onCancel}>Abbrechen</button>
    {#if draft.id !== null}<button type="button" class="btn btn-outline-danger ms-auto" disabled={busy} onclick={onDelete}>Löschen</button>{/if}
  </div>
</form>
