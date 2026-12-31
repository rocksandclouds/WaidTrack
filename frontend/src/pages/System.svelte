<script lang="ts">
  import { onMount } from "svelte";
  import ParcelDistricts from "../components/ParcelDistricts.svelte";
  import { api } from "../core/api";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { Territory, TotpPolicy } from "../core/types";

  let policy = $state<TotpPolicy>("all");
  let territories = $state<Territory[]>([]);

  onMount(async () => {
    try {
      const [s, t] = await Promise.all([api.settings(), api.territories()]);
      policy = s.require_totp;
      territories = t;
    } catch (e) {
      toasts.error(e);
    }
  });

  const save = async (e: Event, fn: () => Promise<unknown>) => {
    e.preventDefault();
    try {
      await fn();
      toasts.message("Gespeichert");
      await session.load();
    } catch (err) {
      toasts.error(err);
    }
  };
</script>

<div class="row g-3">
  {#each territories as t (t.id)}
    <div class="col-md-6">
      <form class="card card-body h-100" onsubmit={(e) => save(e, () => api.renameTerritory(t.id, t.name))}>
        <label class="form-label h6" for="sy-t{t.id}">Name des Reviers</label>
        <input id="sy-t{t.id}" class="form-control mb-3" maxlength="100" required bind:value={t.name} />
        <div><button class="btn btn-success">Speichern</button></div>
      </form>
    </div>
  {/each}
  <div class="col-md-6">
    <form class="card card-body h-100" onsubmit={(e) => save(e, () => api.saveSettings(policy))}>
      <label class="form-label h6" for="sy-totp">Zwei-Faktor-Anmeldung ist Pflicht für</label>
      <select id="sy-totp" class="form-select mb-3" bind:value={policy}>
        <option value="all">alle Benutzer (empfohlen)</option>
        <option value="admins">nur Administratoren</option>
        <option value="none">niemanden</option>
      </select>
      <div><button class="btn btn-success">Speichern</button></div>
    </form>
  </div>
  <div class="col-md-6"><ParcelDistricts /></div>
</div>
