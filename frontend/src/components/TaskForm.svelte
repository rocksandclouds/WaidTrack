<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { api } from "../core/api";
  import { toasts } from "../core/toasts.svelte";
  import type { Facility, Member, Task, TaskInput, TaskItem } from "../core/types";
  import Icon from "./Icon.svelte";

  let { territoryId, task, facilityId = null, facilities, onsaved, ondeleted, oncancel }: {
    territoryId: number;
    /** null = neue Aufgabe */
    task: Task | null;
    /** Vorauswahl für neue Aufgaben */
    facilityId?: number | null;
    facilities: Facility[];
    onsaved: (task: Task) => void;
    ondeleted: (id: number) => void;
    oncancel: () => void;
  } = $props();

  const NAMES = { material: "Material", tool: "Werkzeug" } as const;
  // Kopie: Abbrechen lässt die Aufgabe unverändert
  let draft = $state<TaskInput>(untrack(() => ({
    title: task?.title ?? "", facility_id: task ? task.facility_id : facilityId, note: task?.note ?? "", due_on: task?.due_on ?? null,
    assignee_id: task?.assignee_id ?? null, items: (task?.items ?? []).map((i) => ({ ...i })),
  })));
  let members = $state.raw<Member[]>([]);
  let busy = $state(false);
  // auch zeigen, wenn die Person nicht mehr zum Revier gehört
  const people = $derived(task?.assignee_id && !members.some((m) => m.id === task.assignee_id) ? [...members, { id: task.assignee_id, display_name: task.assignee_name ?? "?" }] : members);

  onMount(() => {
    api.members(territoryId).then((m) => (members = m), toasts.error);
  });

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
  const addItem = (kind: TaskItem["kind"]) => draft.items.push({ kind, name: "", amount: "" });
  const save = (e: Event) => {
    e.preventDefault();
    void run(async () => {
      const body = { ...draft, due_on: draft.due_on || null, items: draft.items.filter((i) => i.name.trim()) };
      onsaved(task ? await api.updateTask(territoryId, task.id, body) : await api.createTask(territoryId, body));
    });
  };
  const remove = () => {
    if (!task || !confirm(`Aufgabe „${task.title}“ löschen?`)) return;
    const { id } = task;
    void run(async () => {
      await api.deleteTask(territoryId, id);
      ondeleted(id);
    });
  };
</script>

<form class="card card-body mb-3" onsubmit={save}>
  <h2 class="h6">{task ? "Aufgabe bearbeiten" : "Neue Aufgabe"}</h2>
  <label class="form-label" for="ta-title">Was ist zu tun?</label>
  <input id="ta-title" class="form-control mb-3" maxlength="200" autocomplete="off" placeholder="z. B. Sprosse tauschen" required bind:value={draft.title} />
  <label class="form-label" for="ta-place">Einrichtung</label>
  <select id="ta-place" class="form-select mb-3" bind:value={draft.facility_id}>
    <option value={null}>ganzes Revier</option>
    {#each facilities as f (f.id)}<option value={f.id}>{f.name}</option>{/each}
  </select>
  <div class="row g-2 mb-3">
    <div class="col-6">
      <label class="form-label" for="ta-who">Zuständig</label>
      <select id="ta-who" class="form-select" bind:value={draft.assignee_id}>
        <option value={null}>offen</option>
        {#each people as m (m.id)}<option value={m.id}>{m.display_name}</option>{/each}
      </select>
    </div>
    <div class="col-6">
      <label class="form-label" for="ta-due">Fällig am</label>
      <input id="ta-due" class="form-control" type="date" bind:value={draft.due_on} />
    </div>
  </div>
  {#each ["material", "tool"] as const as kind (kind)}
    <fieldset class="mb-3">
      <legend class="fs-6 mb-1">{NAMES[kind]}</legend>
      {#each draft.items as item, i (item)}
        {#if item.kind === kind}
          <div class="d-flex gap-2 mb-2">
            <input class="form-control wt-amount" maxlength="50" autocomplete="off" placeholder="Menge" aria-label="Menge" bind:value={item.amount} />
            <input class="form-control" maxlength="100" autocomplete="off" placeholder={kind === "tool" ? "z. B. Säge" : "z. B. Rundholz"} aria-label={NAMES[kind]} bind:value={item.name} />
            <button type="button" class="btn btn-outline-secondary" aria-label="Entfernen" onclick={() => draft.items.splice(i, 1)}><Icon icon="close" /></button>
          </div>
        {/if}
      {/each}
      <button type="button" class="btn btn-sm btn-outline-secondary" disabled={draft.items.length >= 50} onclick={() => addItem(kind)}><Icon icon="add" /> {NAMES[kind]}</button>
    </fieldset>
  {/each}
  <label class="form-label" for="ta-note">Notiz</label>
  <textarea id="ta-note" class="form-control mb-3" rows="2" maxlength="2000" bind:value={draft.note}></textarea>
  <div class="d-flex gap-2">
    <button class="btn btn-success" disabled={busy}>Speichern</button>
    <button type="button" class="btn btn-outline-secondary" onclick={oncancel}>Abbrechen</button>
    {#if task}<button type="button" class="btn btn-outline-danger ms-auto" disabled={busy} onclick={remove}>Löschen</button>{/if}
  </div>
</form>
