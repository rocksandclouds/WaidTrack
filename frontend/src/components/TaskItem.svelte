<script lang="ts">
  import { api } from "../core/api";
  import { formatDateTime } from "../core/format";
  import { session } from "../core/session.svelte";
  import { dueInfo } from "../core/tasks";
  import { toasts } from "../core/toasts.svelte";
  import type { Task } from "../core/types";
  import Icon from "./Icon.svelte";

  let { task, territoryId, place, onchange, onedit }: {
    task: Task;
    territoryId: number;
    /** Name der Einrichtung; weglassen, wenn er schon darüber steht */
    place?: string;
    onchange: (task: Task) => void;
    onedit: () => void;
  } = $props();

  let busy = $state(false);
  const done = $derived(task.done_at !== null);
  const due = $derived(task.due_on ? dueInfo(task.due_on) : null);
  const list = (kind: "material" | "tool") => task.items.filter((i) => i.kind === kind).map((i) => (i.amount ? `${i.amount} ${i.name}` : i.name)).join(", ");

  const toggle = async (e: Event) => {
    const input = e.currentTarget as HTMLInputElement;
    busy = true;
    try {
      onchange(await api.completeTask(territoryId, task.id, input.checked));
    } catch (err) {
      input.checked = done;
      toasts.error(err);
    } finally {
      busy = false;
    }
  };
</script>

<div class="wt-task">
  <input class="form-check-input" type="checkbox" checked={done} disabled={busy || !session.can("tasks.complete")} aria-label="Erledigt: {task.title}" onchange={toggle} />
  <div class="flex-grow-1">
    <div class={{ "text-decoration-line-through text-secondary": done }}>{task.title}</div>
    <div class="small text-secondary">
      {#if place !== undefined}<a href="#/?einrichtung={task.facility_id}" class={["text-decoration-none", { "d-none": task.facility_id === null }]}><Icon icon="place" /> {place}</a>{/if}
      {#if done}<span>erledigt {formatDateTime(task.done_at)}{task.done_by_name ? ` von ${task.done_by_name}` : ""}</span>
      {:else}
        {#if due}<span class={{ "text-danger fw-bold": due.late, "fw-bold": due.soon }}>{due.text}</span>{/if}
        {#if task.assignee_name}<span><Icon icon="person" /> {task.assignee_name}</span>{/if}
      {/if}
    </div>
    {#if task.note}<div class="small wt-note mt-1">{task.note}</div>{/if}
    {#if list("material")}<div class="small mt-1"><b>Material:</b> {list("material")}</div>{/if}
    {#if list("tool")}<div class="small"><b>Werkzeug:</b> {list("tool")}</div>{/if}
  </div>
  {#if session.can("tasks.edit")}<button class="btn btn-sm btn-outline-secondary" aria-label="Bearbeiten: {task.title}" title="Bearbeiten" onclick={onedit}><Icon icon="edit" /></button>{/if}
</div>
