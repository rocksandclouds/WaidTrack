<script lang="ts">
  import { onMount } from "svelte";
  import Icon from "./Icon.svelte";

  let { urls, start, onclose }: { urls: string[]; start: number; onclose: () => void } = $props();
  let dialog: HTMLDialogElement;
  // svelte-ignore state_referenced_locally
  let index = $state(start);
  const step = (n: number) => (index = (index + n + urls.length) % urls.length);
  onMount(() => dialog.showModal());
</script>

<dialog bind:this={dialog} class="wt-viewer" aria-label="Foto" {onclose} onkeydown={(e) => { if (e.key === "ArrowRight") step(1); if (e.key === "ArrowLeft") step(-1); }}>
  <img src={urls[index]} alt="Foto {index + 1} von {urls.length}" />
  <button class="btn btn-light wt-viewer-close" aria-label="Schließen" onclick={() => dialog.close()}><Icon icon="close" /></button>
  {#if urls.length > 1}
    <button class="btn btn-light wt-viewer-prev" aria-label="Voriges Foto" onclick={() => step(-1)}><Icon icon="chevron_left" /></button>
    <button class="btn btn-light wt-viewer-next" aria-label="Nächstes Foto" onclick={() => step(1)}><Icon icon="chevron_right" /></button>
  {/if}
</dialog>
