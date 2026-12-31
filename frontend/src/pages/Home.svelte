<script lang="ts">
  import { session } from "../core/session.svelte";
</script>

{#if session.territory}
  <h1 class="h4">{session.territory.name}</h1>
  <div class="card card-body">
    <p class="mb-1">Hallo {session.user?.display_name}, deine Rolle hier: <b>{session.territory.role}</b></p>
    <p class="mb-0 text-secondary">Karte, Einrichtungen, Aufgaben, Strecke und Wind folgen in den nächsten Versionen.</p>
  </div>
{:else}
  <div class="alert alert-warning">Du bist noch keinem Revier zugeordnet. Bitte wende dich an den Administrator.</div>
{/if}
