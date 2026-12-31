<script lang="ts">
  import { toasts } from "../core/toasts.svelte";
  import type { PasswordLink } from "../core/types";
  import Icon from "./Icon.svelte";

  let { link, name, onClose }: { link: PasswordLink; name: string; onClose: () => void } = $props();
  const url = $derived(location.origin + link.path);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      toasts.message("Link kopiert");
    } catch {
      toasts.error("Kopieren nicht möglich – bitte den Link markieren");
    }
  };
</script>

<div class="alert alert-success" role="status">
  <p class="mb-2">Schick diesen Link an <b>{name}</b>, um das Passwort festzulegen. Er gilt {link.hours} Stunden, funktioniert einmal und wird nur jetzt angezeigt.</p>
  <p class="wt-link small mb-2">{url}</p>
  <button class="btn btn-sm btn-success" onclick={copy}><Icon icon="content_copy" /> Kopieren</button>
  <button class="btn btn-sm btn-outline-secondary" onclick={onClose}>Fertig</button>
</div>
