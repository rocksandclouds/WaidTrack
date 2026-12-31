<script lang="ts">
  import { onMount } from "svelte";
  import Icon from "../components/Icon.svelte";
  import LinkBox from "../components/LinkBox.svelte";
  import { api } from "../core/api";
  import { formatDateTime } from "../core/format";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { PasswordLink, Role, Territory, UserInfo } from "../core/types";

  let users = $state<UserInfo[]>([]);
  let roles = $state<Role[]>([]);
  let territories = $state<Territory[]>([]);
  let link = $state<{ link: PasswordLink; name: string } | null>(null);
  /** id null = neuer Benutzer; roles: Revier → Rolle (0 = kein Zugriff) */
  let form = $state<{ id: number | null; username: string; display_name: string; is_admin: boolean; active: boolean; roles: Record<number, number> } | null>(null);
  let busy = $state(false);

  const load = async () => {
    try {
      [users, roles, territories] = await Promise.all([api.users(), api.roles(), api.territories()]);
    } catch (e) {
      toasts.error(e);
    }
  };
  onMount(load);

  const edit = (u: UserInfo | null) => {
    link = null;
    const hunter = roles.find((r) => r.name === "Jäger")?.id ?? 0;
    form = {
      id: u?.id ?? null, username: u?.username ?? "", display_name: u?.display_name ?? "",
      is_admin: u?.is_admin ?? false, active: u?.active ?? true,
      roles: Object.fromEntries(territories.map((t) => [t.id, u ? (u.memberships.find((m) => m.territory_id === t.id)?.role_id ?? 0) : hunter])),
    };
  };

  const act = async (fn: () => Promise<void>) => {
    if (busy) return;
    busy = true;
    try {
      await fn();
      await load();
    } catch (e) {
      toasts.error(e);
    } finally {
      busy = false;
    }
  };

  const save = (e: Event) => {
    e.preventDefault();
    const f = form!;
    act(async () => {
      const body = {
        display_name: f.display_name, is_admin: f.is_admin, active: f.active,
        memberships: territories.filter((t) => f.roles[t.id]).map((t) => ({ territory_id: t.id, role_id: f.roles[t.id] })),
      };
      if (f.id === null) {
        const created = await api.createUser({ ...body, username: f.username });
        link = { link: created.link, name: created.user.display_name };
      } else {
        await api.updateUser(f.id, body);
        if (f.id === session.user?.id) await session.load();
      }
      form = null;
    });
  };

  const newLink = (id: number, name: string) => act(async () => {
    link = { link: await api.userLink(id), name };
    form = null;
  });
  const resetTotp = (id: number, name: string) => {
    if (confirm(`2FA von ${name} entfernen und alle Geräte abmelden?`)) act(async () => {
      await api.resetTotp(id);
      toasts.message("2FA entfernt");
    });
  };
  const remove = (id: number, name: string) => {
    if (confirm(`${name} endgültig löschen? Zum Sperren reicht „Aktiv“ ausschalten.`)) act(async () => {
      await api.deleteUser(id);
      form = null;
    });
  };

  const roleText = (u: UserInfo) =>
    u.is_admin ? "Administrator" : (roles.find((r) => r.id === u.memberships[0]?.role_id)?.name ?? "ohne Revier");
</script>

{#if link}<LinkBox link={link.link} name={link.name} onClose={() => (link = null)} />{/if}

{#if form}
  <form class="card card-body mb-3" onsubmit={save}>
    <h2 class="h6">{form.id === null ? "Neuer Benutzer" : `${form.username} bearbeiten`}</h2>
    <div class="row g-3">
      {#if form.id === null}
        <div class="col-sm-6">
          <label class="form-label" for="us-name">Benutzername</label>
          <input id="us-name" class="form-control" autocapitalize="none" autocomplete="off" spellcheck="false" pattern="[A-Za-z0-9._\-]+" title="Buchstaben ohne Umlaute, Ziffern, Punkt, Strich" minlength="2" maxlength="50" required bind:value={form.username} />
        </div>
      {/if}
      <div class="col-sm-6">
        <label class="form-label" for="us-display">Anzeigename</label>
        <input id="us-display" class="form-control" autocomplete="off" maxlength="100" required bind:value={form.display_name} />
      </div>
      {#each territories as t (t.id)}
        <div class="col-sm-6">
          <label class="form-label" for="us-role-{t.id}">Rolle{territories.length > 1 ? ` in ${t.name}` : ""}</label>
          <select id="us-role-{t.id}" class="form-select" disabled={form.is_admin} bind:value={form.roles[t.id]}>
            <option value={0}>kein Zugriff</option>
            {#each roles as r (r.id)}<option value={r.id}>{r.name}</option>{/each}
          </select>
        </div>
      {/each}
      <div class="col-12">
        <div class="form-check form-switch">
          <input id="us-admin" type="checkbox" class="form-check-input" bind:checked={form.is_admin} />
          <label class="form-check-label" for="us-admin">Administrator (alle Rechte, verwaltet Benutzer und Rollen)</label>
        </div>
        {#if form.id !== null}
          <div class="form-check form-switch">
            <input id="us-active" type="checkbox" class="form-check-input" bind:checked={form.active} />
            <label class="form-check-label" for="us-active">Aktiv (darf sich anmelden)</label>
          </div>
        {/if}
      </div>
    </div>
    <div class="d-flex flex-wrap gap-2 mt-3">
      <button class="btn btn-success" disabled={busy}>Speichern</button>
      <button type="button" class="btn btn-outline-secondary" onclick={() => (form = null)}>Abbrechen</button>
      {#if form.id !== null}
        <button type="button" class="btn btn-outline-secondary ms-sm-auto" onclick={() => newLink(form!.id!, form!.display_name)}>Passwort-Link</button>
        <button type="button" class="btn btn-outline-secondary" onclick={() => resetTotp(form!.id!, form!.display_name)}>2FA zurücksetzen</button>
        <button type="button" class="btn btn-outline-danger" onclick={() => remove(form!.id!, form!.display_name)}>Löschen</button>
      {/if}
    </div>
  </form>
{:else}
  <button class="btn btn-success mb-3" onclick={() => edit(null)}><Icon icon="person_add" /> Neuer Benutzer</button>
{/if}

<div class="list-group">
  {#each users as u (u.id)}
    <button class="list-group-item list-group-item-action d-flex align-items-center gap-2" onclick={() => edit(u)}>
      <div class="me-auto">
        <b>{u.display_name}</b> <span class="text-secondary">{u.username}</span>
        <div class="small text-secondary">{roleText(u)} · letzte Anmeldung: {formatDateTime(u.last_login_at)}</div>
      </div>
      {#if !u.active}<span class="badge text-bg-secondary">gesperrt</span>
      {:else if !u.has_password}<span class="badge text-bg-warning">eingeladen</span>
      {:else if !u.totp_active}<span class="badge text-bg-warning">ohne 2FA</span>{/if}
    </button>
  {/each}
</div>
