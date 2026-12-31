<script lang="ts">
  import { onMount } from "svelte";
  import Icon from "../components/Icon.svelte";
  import { api } from "../core/api";
  import { toasts } from "../core/toasts.svelte";
  import type { Permission, Role } from "../core/types";

  let roles = $state<Role[]>([]);
  let permissions = $state<{ key: Permission; label: string }[]>([]);
  let form = $state<{ id: number | null; name: string; permissions: Permission[] } | null>(null);
  let busy = $state(false);

  const load = async () => {
    try {
      [roles, permissions] = await Promise.all([api.roles(), api.permissions()]);
    } catch (e) {
      toasts.error(e);
    }
  };
  onMount(load);

  const act = async (fn: () => Promise<unknown>) => {
    if (busy) return;
    busy = true;
    try {
      await fn();
      form = null;
      await load();
    } catch (e) {
      toasts.error(e);
    } finally {
      busy = false;
    }
  };
  const save = (e: Event) => {
    e.preventDefault();
    const { id, name, permissions } = form!;
    act(() => (id === null ? api.createRole({ name, permissions }) : api.updateRole(id, { name, permissions })));
  };
  const remove = (id: number, name: string) => {
    if (confirm(`Rolle „${name}“ löschen?`)) act(() => api.deleteRole(id));
  };
</script>

<p class="text-secondary">Karte, Einrichtungen, Aufgaben und Wind sehen alle Mitglieder des Reviers. Die Rolle legt fest, was sie ändern dürfen.</p>
{#if form}
  <form class="card card-body mb-3" onsubmit={save}>
    <label class="form-label" for="ro-name">Name der Rolle</label>
    <input id="ro-name" class="form-control mb-3" maxlength="100" required bind:value={form.name} />
    {#each permissions as p (p.key)}
      <div class="form-check form-switch">
        <input id="ro-{p.key}" type="checkbox" class="form-check-input" value={p.key} bind:group={form.permissions} />
        <label class="form-check-label" for="ro-{p.key}">{p.label}</label>
      </div>
    {/each}
    <div class="d-flex gap-2 mt-3">
      <button class="btn btn-success" disabled={busy}>Speichern</button>
      <button type="button" class="btn btn-outline-secondary" onclick={() => (form = null)}>Abbrechen</button>
      {#if form.id !== null}
        <button type="button" class="btn btn-outline-danger ms-auto" onclick={() => remove(form!.id!, form!.name)}>Löschen</button>
      {/if}
    </div>
  </form>
{:else}
  <button class="btn btn-success mb-3" onclick={() => (form = { id: null, name: "", permissions: [] })}><Icon icon="add" /> Neue Rolle</button>
{/if}
<div class="list-group">
  {#each roles as r (r.id)}
    <button class="list-group-item list-group-item-action" onclick={() => (form = { id: r.id, name: r.name, permissions: [...r.permissions] })}>
      <b>{r.name}</b>
      <div class="small text-secondary">{permissions.filter((p) => r.permissions.includes(p.key)).map((p) => p.label).join(" · ") || "nur ansehen"}</div>
    </button>
  {/each}
</div>
