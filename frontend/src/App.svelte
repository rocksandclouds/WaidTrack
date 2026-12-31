<script lang="ts">
  import Icon from "./components/Icon.svelte";
  import TotpSetup from "./components/TotpSetup.svelte";
  import Wordmark from "./components/Wordmark.svelte";
  import { router } from "./core/router.svelte";
  import { session } from "./core/session.svelte";
  import { theme } from "./core/theme.svelte";
  import { toasts } from "./core/toasts.svelte";
  import Account from "./pages/Account.svelte";
  import Admin from "./pages/Admin.svelte";
  import Harvest from "./pages/Harvest.svelte";
  import Home from "./pages/Home.svelte";
  import Login from "./pages/Login.svelte";
  import Tasks from "./pages/Tasks.svelte";
  import SetPassword from "./pages/SetPassword.svelte";

  session.load();

  const PAGES = [["/", "Karte", "map"], ["/aufgaben", "Aufgaben", "checklist"], ["/strecke", "Strecke", "pets"]] as const;

  const user = $derived(session.user);
  const linkToken = $derived(router.path === "/passwort" ? router.query.get("token") : null);
  const adminTab = $derived(/^\/verwaltung(?:\/(\w+))?$/.exec(router.path));
  const logout = async () => {
    try {
      await session.logout();
      router.go("/");
    } catch (e) {
      toasts.error(e);
    }
  };
</script>

{#snippet themeButton(extra = "")}
  <button class="btn btn-outline-secondary {extra}" title="Hell/Dunkel" aria-label="Hell/Dunkel umschalten" onclick={() => theme.toggle()}><Icon icon={theme.current === "dark" ? "light_mode" : "dark_mode"} /></button>
{/snippet}

{#snippet pages()}
  {#each PAGES as [path, label, icon] (path)}
    <a class={["nav-link", { active: router.path === path }]} href="#{path}"><Icon {icon} /><span> {label}</span></a>
  {/each}
{/snippet}

{#if linkToken || !user || user.totp_missing}
  <main class="container wt-narrow py-4">
    <div class="d-flex align-items-center justify-content-between mb-4"><Wordmark />{@render themeButton()}</div>
    {#if linkToken}
      {#key linkToken}<SetPassword token={linkToken} />{/key}
    {:else if session.error}
      <div class="alert alert-danger">{session.error}</div>
      <button class="btn btn-success" onclick={() => session.load()}>Erneut versuchen</button>
    {:else if user === undefined}
      <div class="text-center"><div class="spinner-border text-success" role="status" aria-label="Lädt"></div></div>
    {:else if user === null}
      <Login />
    {:else}
      <div class="card card-body p-4">
        <h1 class="h4">Zwei-Faktor-Anmeldung einrichten</h1>
        <p>WaidTrack ist aus dem Internet erreichbar. Deshalb brauchst du neben dem Passwort einen Code vom Handy.</p>
        <TotpSetup active={false} onDone={() => session.load()} />
      </div>
      <button class="btn btn-link mt-2" onclick={logout}>Abmelden</button>
    {/if}
  </main>
{:else}
  <nav class="navbar wl-navbar sticky-top">
    <div class="container flex-nowrap">
      <a class="navbar-brand" href="#/"><Wordmark /></a>
      <div class="d-flex align-items-center gap-2">
        {#if session.territory}<div class="d-none d-md-flex gap-2">{@render pages()}</div>{/if}
        {#if user.is_admin}
          <a class={["nav-link", { active: adminTab }]} href="#/verwaltung" title="Verwaltung" aria-label="Verwaltung"><Icon icon="admin_panel_settings" /><span class="d-none d-md-inline"> Verwaltung</span></a>
        {/if}
        <a class={["nav-link", { active: router.path === "/konto" }]} href="#/konto" title="Mein Konto" aria-label="Mein Konto"><Icon icon="account_circle" /><span class="d-none d-md-inline"> {user.display_name}</span></a>
        <!-- am Handy ist hier kein Platz, dort stehen beide auf der Kontoseite -->
        {@render themeButton("d-none d-md-block")}
        <button class="btn btn-outline-secondary d-none d-md-block" title="Abmelden" aria-label="Abmelden" onclick={logout}><Icon icon="logout" /></button>
      </div>
    </div>
  </nav>
  <main class="container py-4">
    {#if router.path === "/konto"}
      <div class="d-flex d-md-none gap-2 mb-3">{@render themeButton()}<button class="btn btn-outline-secondary" onclick={logout}><Icon icon="logout" /> Abmelden</button></div>
      <Account />
    {:else if adminTab && user.is_admin}<Admin tab={adminTab[1] ?? ""} />
    {:else if router.path === "/aufgaben" && session.territory}<Tasks territoryId={session.territory.id} />
    {:else if router.path === "/strecke" && session.territory}<Harvest territoryId={session.territory.id} />
    {:else}<Home />{/if}
  </main>
  <footer class="container pb-4 small text-secondary">WaidTrack {__WAIDTRACK_VERSION__}</footer>
  {#if session.territory}<nav class="wt-tabs d-md-none" aria-label="Seiten">{@render pages()}</nav>{/if}
{/if}

<div class="wt-toasts" aria-live="polite">
  {#each toasts.items as t (t.id)}<div class="alert {t.error ? 'alert-danger' : 'alert-success'} mb-0 py-2">{t.text}</div>{/each}
</div>
