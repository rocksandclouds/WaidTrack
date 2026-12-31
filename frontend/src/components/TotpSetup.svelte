<script lang="ts">
  import qrcode from "qrcode-generator";
  import { api } from "../core/api";
  import { toasts } from "../core/toasts.svelte";

  let { active, onDone }: { /** 2FA ist schon an (Wechsel) */ active: boolean; onDone: () => void } = $props();

  let password = $state("");
  let currentCode = $state("");
  let code = $state("");
  let setup = $state<{ secret: string; uri: string } | null>(null);
  let recovery = $state<string[] | null>(null);
  let busy = $state(false);

  const qr = $derived.by(() => {
    if (!setup) return "";
    const q = qrcode(0, "M");
    q.addData(setup.uri);
    q.make();
    return q.createDataURL(6, 12);
  });

  const run = (fn: () => Promise<void>) => async (e: Event) => {
    e.preventDefault();
    if (busy) return;
    busy = true;
    try {
      await fn();
    } catch (err) {
      toasts.error(err);
    } finally {
      busy = false;
    }
  };

  const start = run(async () => {
    setup = await api.startTotp(password, currentCode);
    password = currentCode = "";
  });
  const confirm = run(async () => {
    recovery = await api.confirmTotp(code);
    setup = null;
  });

  const download = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([`WaidTrack – Wiederherstellungscodes\n\n${recovery!.join("\n")}\n`], { type: "text/plain" }));
    a.download = "waidtrack-wiederherstellung.txt";
    a.click();
    URL.revokeObjectURL(a.href);
  };
</script>

{#if recovery}
  <p><b>Wiederherstellungscodes sichern!</b> Falls das Handy fehlt, ersetzt jeder dieser Codes einmal den Code aus der App. Sie werden nur jetzt angezeigt.</p>
  <ul class="wt-codes list-unstyled">{#each recovery as c (c)}<li>{c}</li>{/each}</ul>
  <button class="btn btn-outline-secondary" onclick={download}>Als Datei speichern</button>
  <button class="btn btn-success" onclick={onDone}>Ich habe sie gesichert</button>
{:else if setup}
  <form onsubmit={confirm}>
    <p>Scanne den Code mit einer Authenticator-App (z. B. Aegis, 2FAS, Google Authenticator oder dein Passwortmanager).</p>
    <img class="wt-qr" src={qr} alt="QR-Code für die Authenticator-App" />
    <p class="small text-secondary mt-2">Ohne Kamera: <a href={setup.uri}>in der App öffnen</a> oder Schlüssel eintippen: <span class="wt-link font-monospace">{setup.secret}</span></p>
    <label class="form-label" for="totp-code">Code aus der App</label>
    <input id="totp-code" class="form-control mb-3" inputmode="numeric" autocomplete="one-time-code" maxlength="7" required bind:value={code} />
    <button class="btn btn-success w-100" disabled={busy}>Bestätigen</button>
  </form>
{:else}
  <form onsubmit={start}>
    <label class="form-label" for="totp-pw">Zur Sicherheit: dein Passwort</label>
    <input id="totp-pw" type="password" class="form-control mb-3" autocomplete="current-password" required bind:value={password} />
    {#if active}
      <label class="form-label" for="totp-old">Bisheriger Code (oder Wiederherstellungscode)</label>
      <input id="totp-old" class="form-control mb-3" autocomplete="one-time-code" required bind:value={currentCode} />
    {/if}
    <button class="btn btn-success" disabled={busy}>{active ? "Neu einrichten" : "Einrichten"}</button>
  </form>
{/if}
