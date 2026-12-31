<script lang="ts">
  import { session } from "../core/session.svelte";
</script>

{#if session.territory}
  {#key session.territory.id}
    <!-- Leaflet erst mit der Karte laden -->
    {#await import("./MapPage.svelte")}
      <div class="text-center py-5"><div class="spinner-border text-success" role="status" aria-label="Lädt"></div></div>
    {:then { default: MapPage }}
      <MapPage territoryId={session.territory.id} />
    {:catch}
      <div class="alert alert-danger">Die Karte konnte nicht geladen werden. Bitte die Seite neu laden.</div>
    {/await}
  {/key}
{:else}
  <div class="alert alert-warning">Du bist noch keinem Revier zugeordnet. Bitte wende dich an den Administrator.</div>
{/if}
