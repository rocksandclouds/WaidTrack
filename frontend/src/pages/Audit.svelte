<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "../core/api";
  import { formatDateTime } from "../core/format";
  import { toasts } from "../core/toasts.svelte";
  import type { AuditEntry } from "../core/types";

  const LABELS: Record<string, string> = {
    "login.ok": "Anmeldung", "login.failed": "Anmeldung fehlgeschlagen", "login.blocked": "Anmeldung gesperrt",
    "reauth.failed": "Passwortabfrage fehlgeschlagen", "password.set": "Passwort geändert", "totp.enabled": "2FA eingerichtet",
    "totp.reset": "2FA zurückgesetzt", "user.created": "Benutzer angelegt", "user.updated": "Benutzer geändert",
    "user.deleted": "Benutzer gelöscht", "user.link": "Passwort-Link erstellt", "admin.link": "Administrator-Link erstellt",
    "role.created": "Rolle angelegt", "role.updated": "Rolle geändert", "role.deleted": "Rolle gelöscht",
    "settings.updated": "Einstellung geändert", "boundary.updated": "Reviergrenze", "parcels.loaded": "Flurstücke geladen",
    "parcels.deleted": "Flurstücke gelöscht", "facility.deleted": "Einrichtung gelöscht", "task.deleted": "Aufgabe gelöscht",
    "harvest.shared": "Strecke freigegeben für", "harvest.deleted": "Stück gelöscht",
  };
  const PAGE = 100;
  let entries = $state<AuditEntry[]>([]);
  let more = $state(false);

  const load = async () => {
    try {
      const page = await api.audit(entries.at(-1)?.id);
      entries = [...entries, ...page];
      more = page.length === PAGE;
    } catch (e) {
      toasts.error(e);
    }
  };
  onMount(load);
</script>

<div class="card table-responsive">
  <table class="table table-sm mb-0 align-middle">
    <thead><tr><th>Zeit</th><th>Benutzer</th><th>Ereignis</th><th>Details</th><th>Adresse</th></tr></thead>
    <tbody>
      {#each entries as e (e.id)}
        <tr class={{ "table-warning": /failed|blocked/.test(e.action) }}>
          <td class="text-nowrap">{formatDateTime(e.at)}</td><td>{e.username}</td><td>{LABELS[e.action] ?? e.action}</td><td>{e.detail}</td><td>{e.ip}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</div>
{#if more}<button class="btn btn-outline-secondary mt-3" onclick={load}>Ältere laden</button>{/if}
