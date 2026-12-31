<script lang="ts">
  import { onMount } from "svelte";
  import Icon from "../components/Icon.svelte";
  import TotpSetup from "../components/TotpSetup.svelte";
  import { api } from "../core/api";
  import { deviceName, formatDateTime } from "../core/format";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";
  import type { SessionInfo } from "../core/types";

  let sessions = $state<SessionInfo[]>([]);
  let form = $state({ current: "", next: "", repeat: "", code: "" });
  let totpOpen = $state(false);
  let busy = $state(false);

  const load = async () => {
    try {
      sessions = await api.sessions();
    } catch (e) {
      toasts.error(e);
    }
  };
  onMount(load);

  const changePassword = async (e: Event) => {
    e.preventDefault();
    if (busy) return;
    if (form.next !== form.repeat) return toasts.error("Die Passwörter stimmen nicht überein");
    busy = true;
    try {
      await api.changePassword(form.current, form.next, form.code);
      form = { current: "", next: "", repeat: "", code: "" };
      toasts.message("Passwort geändert, andere Geräte wurden abgemeldet");
      await load();
    } catch (err) {
      toasts.error(err);
    } finally {
      busy = false;
    }
  };

  const end = async (s: SessionInfo) => {
    try {
      await api.endSession(s.id);
      await load();
    } catch (e) {
      toasts.error(e);
    }
  };
</script>

<h1 class="h4 mb-3">Mein Konto</h1>
<div class="row g-3">
  <div class="col-lg-6">
    <div class="card card-body">
      <h2 class="h6">Zwei-Faktor-Anmeldung</h2>
      {#if totpOpen}
        <TotpSetup active={session.user!.totp_active} onDone={async () => { totpOpen = false; await session.load(); await load(); }} />
      {:else}
        <p>{session.user!.totp_active ? "Aktiv. Beim Handywechsel hier neu einrichten; dabei entstehen auch neue Wiederherstellungscodes." : "Nicht eingerichtet."}</p>
        <div><button class="btn btn-outline-secondary" onclick={() => (totpOpen = true)}><Icon icon="phonelink_lock" /> {session.user!.totp_active ? "Neu einrichten" : "Einrichten"}</button></div>
      {/if}
    </div>
  </div>
  <div class="col-lg-6">
    <form class="card card-body" onsubmit={changePassword}>
      <h2 class="h6">Passwort ändern</h2>
      <label class="form-label" for="ac-cur">Bisheriges Passwort</label>
      <input id="ac-cur" type="password" class="form-control mb-2" autocomplete="current-password" required bind:value={form.current} />
      <label class="form-label" for="ac-new">Neues Passwort (mindestens 12 Zeichen)</label>
      <input id="ac-new" type="password" class="form-control mb-2" autocomplete="new-password" minlength="12" maxlength="200" required bind:value={form.next} />
      <label class="form-label" for="ac-rep">Wiederholen</label>
      <input id="ac-rep" type="password" class="form-control mb-2" autocomplete="new-password" required bind:value={form.repeat} />
      {#if session.user!.totp_active}
        <label class="form-label" for="ac-code">Code aus der Authenticator-App</label>
        <input id="ac-code" class="form-control mb-2" autocomplete="one-time-code" required bind:value={form.code} />
      {/if}
      <div class="mt-2"><button class="btn btn-success" disabled={busy}>Speichern</button></div>
    </form>
  </div>
  <div class="col-12">
    <h2 class="h6">Angemeldete Geräte</h2>
    <ul class="list-group">
      {#each sessions as s (s.id)}
        <li class="list-group-item d-flex align-items-center gap-2">
          <div class="me-auto">
            <b>{deviceName(s.user_agent)}</b> {#if s.current}<span class="badge text-bg-success">dieses Gerät</span>{/if}
            <div class="small text-secondary">{s.ip} · zuletzt {formatDateTime(s.last_seen_at)}</div>
          </div>
          {#if !s.current}<button class="btn btn-sm btn-outline-secondary" onclick={() => end(s)}>Abmelden</button>{/if}
        </li>
      {/each}
    </ul>
  </div>
</div>
