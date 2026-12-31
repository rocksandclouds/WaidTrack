<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "../core/api";
  import { router } from "../core/router.svelte";
  import { session } from "../core/session.svelte";
  import { toasts } from "../core/toasts.svelte";

  let { token }: { token: string } = $props();
  let user = $state<{ username: string; display_name: string } | null>(null);
  let error = $state("");
  let password = $state("");
  let repeat = $state("");
  let busy = $state(false);

  onMount(async () => {
    try {
      user = await api.linkInfo(token);
    } catch (e) {
      error = (e as Error).message;
    }
  });

  const submit = async (e: Event) => {
    e.preventDefault();
    if (busy) return;
    if (password !== repeat) {
      error = "Die Passwörter stimmen nicht überein";
      return;
    }
    busy = true;
    error = "";
    try {
      await api.acceptLink(token, password);
      toasts.message("Passwort gespeichert – bitte anmelden");
      // Token aus Adresse und Verlauf entfernen
      history.replaceState(null, "", "#/");
      router.refresh();
      await session.load();
    } catch (err) {
      error = (err as Error).message;
    } finally {
      busy = false;
    }
  };
</script>

<form class="card card-body p-4" onsubmit={submit}>
  <h1 class="h4 mb-3">Passwort festlegen</h1>
  {#if error}<div class="alert alert-danger" role="alert">{error}</div>{/if}
  {#if user}
    <p>Hallo {user.display_name}! Dein Benutzername ist <b>{user.username}</b>.</p>
    <input type="hidden" autocomplete="username" value={user.username} />
    <label class="form-label" for="sp-pw">Neues Passwort (mindestens 12 Zeichen)</label>
    <input id="sp-pw" type="password" class="form-control mb-3" autocomplete="new-password" minlength="12" maxlength="200" required bind:value={password} />
    <label class="form-label" for="sp-pw2">Wiederholen</label>
    <input id="sp-pw2" type="password" class="form-control mb-3" autocomplete="new-password" required bind:value={repeat} />
    <button class="btn btn-success w-100" disabled={busy}>Speichern</button>
  {:else if error}
    <p class="mb-0">Bitte lass dir vom Administrator einen neuen Link geben. <a href="#/">Zur Anmeldung</a></p>
  {/if}
</form>
