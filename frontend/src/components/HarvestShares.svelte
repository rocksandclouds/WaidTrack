<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "../core/api";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { Member } from "../core/types";

  let { territoryId, onclose }: { territoryId: number; onclose: () => void } = $props();
  let members = $state.raw<Member[]>([]);
  let chosen = $state<number[]>([]);
  let loaded = $state(false);

  onMount(async () => {
    try {
      const [m, ids] = await Promise.all([api.members(territoryId), api.harvestShares(territoryId)]);
      members = m.filter((x) => x.id !== session.user?.id);
      // wer nicht mehr zum Revier gehört, fällt beim Speichern heraus
      chosen = ids.filter((id) => members.some((x) => x.id === id));
      loaded = true;
    } catch (e) {
      toasts.error(e);
    }
  });
  const save = async (e: Event) => {
    e.preventDefault();
    try {
      await api.saveHarvestShares(territoryId, chosen);
      toasts.message(chosen.length ? "Freigabe gespeichert" : "Deine Strecke ist für niemanden freigegeben");
      onclose();
    } catch (err) {
      toasts.error(err);
    }
  };
</script>

<form class="card card-body mb-3" onsubmit={save}>
  <h2 class="h6">Wer darf meine Strecke sehen?</h2>
  <p class="small text-secondary">Gilt für alle deine Stücke samt Fotos und Fundort, auch für künftige. Einzelne kannst du beim Bearbeiten ausnehmen. Administratoren sehen immer alles.</p>
  {#each members as m (m.id)}
    <div class="form-check"><input id="hs-{m.id}" type="checkbox" class="form-check-input" value={m.id} bind:group={chosen} /><label class="form-check-label" for="hs-{m.id}">{m.display_name}</label></div>
  {:else}{#if loaded}<p>Außer dir ist noch niemand im Revier.</p>{/if}{/each}
  <div class="d-flex gap-2 mt-3">
    <button class="btn btn-success" disabled={!loaded}>Speichern</button>
    <button type="button" class="btn btn-outline-secondary" onclick={onclose}>Abbrechen</button>
  </div>
</form>
