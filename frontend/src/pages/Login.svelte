<script lang="ts">
  import { api } from "../core/api";
  import { session } from "../core/session.svelte";

  let username = $state("");
  let password = $state("");
  let code = $state("");
  let needCode = $state(false);
  let error = $state("");
  let busy = $state(false);

  const focus = (el: HTMLElement) => el.focus();

  const submit = async (e: Event) => {
    e.preventDefault();
    if (busy) return;
    busy = true;
    error = "";
    try {
      if ((await api.login(username, password, code)) === "code_required") needCode = true;
      else await session.load();
    } catch (err) {
      error = (err as Error).message;
      code = "";
    } finally {
      busy = false;
    }
  };
</script>

<form class="card card-body p-4" onsubmit={submit}>
  <h1 class="h4 mb-3">Anmelden</h1>
  {#if !window.isSecureContext}
    <div class="alert alert-warning">Diese Verbindung ist nicht verschlüsselt. Die Anmeldung funktioniert nur über HTTPS.</div>
  {/if}
  {#if error}<div class="alert alert-danger" role="alert">{error}</div>{/if}
  {#if needCode}
    <label class="form-label" for="li-code">Code aus der Authenticator-App</label>
    <input id="li-code" class="form-control mb-1" autocomplete="one-time-code" maxlength="40" required {@attach focus} bind:value={code} />
    <p class="small text-secondary">Handy nicht dabei? Nimm einen Wiederherstellungscode.</p>
    <button class="btn btn-success w-100 mb-2" disabled={busy}>Anmelden</button>
    <button type="button" class="btn btn-outline-secondary w-100" onclick={() => { needCode = false; password = code = error = ""; }}>Zurück</button>
  {:else}
    <label class="form-label" for="li-user">Benutzername</label>
    <input id="li-user" class="form-control mb-3" autocomplete="username" autocapitalize="none" spellcheck="false" required bind:value={username} />
    <label class="form-label" for="li-pw">Passwort</label>
    <input id="li-pw" type="password" class="form-control mb-3" autocomplete="current-password" required bind:value={password} />
    <button class="btn btn-success w-100" disabled={busy}>Weiter</button>
  {/if}
</form>
