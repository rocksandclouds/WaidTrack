<script lang="ts">
  import { onMount } from "svelte";
  import Icon from "../components/Icon.svelte";
  import TaskForm from "../components/TaskForm.svelte";
  import TaskItem from "../components/TaskItem.svelte";
  import { api } from "../core/api";
  import { session } from "../core/session.svelte";
  import { byUrgency, packList } from "../core/tasks";
  import { toasts } from "../core/toasts.svelte";
  import type { Facility, Task } from "../core/types";

  let { territoryId }: { territoryId: number } = $props();

  type View = "open" | "mine" | "done";
  const VIEWS: [View, string][] = [["open", "Offen"], ["mine", "Meine"], ["done", "Erledigt"]];
  let view = $state<View>("open");
  let tasks = $state.raw<Task[]>([]);
  let facilities = $state.raw<Facility[]>([]);
  let loaded = $state(false);
  /** Aufgabe im Formular; "new" = neue */
  let editing = $state.raw<Task | "new" | null>(null);
  let packing = $state(false);
  let request = 0;

  const shown = $derived(view === "mine" ? tasks.filter((t) => t.assignee_id === session.user?.id) : tasks);
  const pack = $derived(packList(shown.filter((t) => !t.done_at)));
  const names = $derived(new Map(facilities.map((f) => [f.id, f.name])));

  const load = async () => {
    const mine = ++request;
    try {
      const list = await api.tasks(territoryId, view === "done");
      if (mine !== request) return;
      tasks = list;
      loaded = true;
    } catch (e) {
      toasts.error(e);
    }
  };
  onMount(() => {
    void load();
    api.facilities(territoryId).then((f) => (facilities = f), toasts.error);
  });

  const open = (v: View) => {
    view = v;
    editing = null;
    loaded = false;
    void load();
  };
  const saved = (task: Task) => {
    editing = null;
    if (view === "done" && !task.done_at) return open("open");
    tasks = [...tasks.filter((t) => t.id !== task.id), task];
    if (view !== "done") tasks = tasks.sort(byUrgency);
  };
</script>

{#snippet packed(title: string, entries: typeof pack.material)}
  {#if entries.length}
    <h3 class="h6 mt-2">{title}</h3>
    {#each entries as e (e.name)}
      <label class="d-flex gap-2 mb-1"><input class="form-check-input flex-shrink-0" type="checkbox" /><span>{e.name}{e.amounts.length ? `: ${e.amounts.join(" + ")}` : ""} <span class="small text-secondary">({e.tasks.join(", ")})</span></span></label>
    {/each}
  {/if}
{/snippet}

<div class="wt-column">
  <div class="d-flex flex-wrap align-items-center gap-2 mb-3">
    <h1 class="h4 mb-0 me-auto">Aufgaben</h1>
    {#if session.can("tasks.edit")}<button class="btn btn-success" onclick={() => (editing = "new")}><Icon icon="add_task" /> Aufgabe</button>{/if}
  </div>
  <div class="d-flex flex-wrap gap-2 mb-3">
    <div class="btn-group" role="group" aria-label="Ansicht">
      {#each VIEWS as [key, label] (key)}<button class={["btn btn-sm", view === key ? "btn-success" : "btn-outline-secondary"]} aria-pressed={view === key} onclick={() => open(key)}>{label}</button>{/each}
    </div>
    {#if view !== "done" && (pack.material.length || pack.tool.length)}
      <button class={["btn btn-sm", packing ? "btn-success" : "btn-outline-secondary"]} aria-pressed={packing} onclick={() => (packing = !packing)}><Icon icon="backpack" /> Packliste</button>
    {/if}
  </div>
  {#if editing}
    {#key editing}
      <TaskForm {territoryId} {facilities} task={editing === "new" ? null : editing} onsaved={saved} ondeleted={(id) => { tasks = tasks.filter((t) => t.id !== id); editing = null; }} oncancel={() => (editing = null)} />
    {/key}
  {/if}
  {#if packing && view !== "done"}
    <div class="card card-body mb-3">
      <h2 class="h6 mb-0">Packliste für {view === "mine" ? "meine" : "alle"} offenen Aufgaben</h2>
      {@render packed("Material", pack.material)}
      {@render packed("Werkzeug", pack.tool)}
    </div>
  {/if}
  {#if shown.length}
    <div class="card">
      {#each shown as t (t.id)}
        <TaskItem task={t} {territoryId} place={t.facility_id === null ? "" : (names.get(t.facility_id) ?? "")} onchange={(n) => (tasks = tasks.map((x) => (x.id === n.id ? n : x)))} onedit={() => { editing = t; scrollTo({ top: 0, behavior: "smooth" }); }} />
      {/each}
    </div>
  {:else if loaded}
    <p class="text-secondary">{view === "done" ? "Noch nichts erledigt." : view === "mine" ? "Dir ist gerade nichts zugewiesen." : "Keine offenen Aufgaben."}</p>
  {/if}
</div>
