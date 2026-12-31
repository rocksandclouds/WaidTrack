<script lang="ts">
  import Audit from "./Audit.svelte";
  import Roles from "./Roles.svelte";
  import System from "./System.svelte";
  import Users from "./Users.svelte";

  let { tab }: { tab: string } = $props();
  const TABS = { benutzer: ["Benutzer", Users], rollen: ["Rollen", Roles], system: ["Einstellungen", System], protokoll: ["Protokoll", Audit] } as const;
  const current = $derived(tab in TABS ? (tab as keyof typeof TABS) : "benutzer");
  const Page = $derived(TABS[current][1]);
</script>

<h1 class="h4 mb-3">Verwaltung</h1>
<ul class="nav nav-tabs mb-3">
  {#each Object.entries(TABS) as [key, [label]] (key)}
    <li class="nav-item"><a class={["nav-link", { active: key === current }]} aria-current={key === current ? "page" : undefined} href="#/verwaltung/{key}">{label}</a></li>
  {/each}
</ul>
<Page />
