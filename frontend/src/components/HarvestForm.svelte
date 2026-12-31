<script lang="ts">
  import { onDestroy, untrack } from "svelte";
  import { api, photoUrl } from "../core/api";
  import { ANIMAL_TYPES, kgText, parseKg, sexOfType, SPECIES } from "../core/harvest";
  import { type PreparedPhoto, preparePhoto, releasePhoto } from "../core/photo";
  import { session } from "../core/session.svelte";
  import { today } from "../core/tasks";
  import { toasts } from "../core/toasts.svelte";
  import type { Boundary, Facility, Harvest, HarvestInput, Position, Sex } from "../core/types";
  import Icon from "./Icon.svelte";

  let { territoryId, entry, facilities, boundary, onsaved, ondeleted, oncancel }: {
    territoryId: number;
    /** null = neues Stück */
    entry: Harvest | null;
    facilities: Facility[];
    boundary: Boundary | null;
    onsaved: (h: Harvest) => void;
    ondeleted: (id: number) => void;
    oncancel: () => void;
  } = $props();

  const MAX_PHOTOS = 12;
  const position = (lat?: number | null, lon?: number | null): Position | null => (lat == null || lon == null ? null : { lat, lon });
  let draft = $state(untrack(() => ({
    species: entry?.species ?? "Reh", animal_type: entry?.animal_type ?? "", sex: (entry?.sex ?? null) as Sex | null,
    harvested_on: entry?.harvested_on ?? today(), harvested_at: entry?.harvested_at ?? "", hunter: entry ? entry.hunter : (session.user?.display_name ?? ""),
    facility_id: entry?.facility_id ?? null, place: entry?.place ?? "", note: entry?.note ?? "", private: entry?.private ?? false,
  })));
  let weight = $state(untrack(() => kgText(entry?.dressed_weight_g ?? null)));
  let found = $state<Position | null>(untrack(() => position(entry?.lat, entry?.lon)));
  let shot = $state<Position | null>(untrack(() => position(entry?.shot_lat, entry?.shot_lon)));
  /** schon gespeichertes Stück; nach dem ersten Speichern gesetzt, falls danach ein Foto scheitert */
  let saved = $state.raw(untrack(() => entry));
  let added = $state.raw<PreparedPhoto[]>([]);
  let removed = $state.raw<number[]>([]);
  let busy = $state("");

  const kept = $derived((saved?.photos ?? []).filter((p) => !removed.includes(p.id)));
  const types = $derived(ANIMAL_TYPES[draft.species] ?? []);
  const facility = $derived(facilities.find((f) => f.id === draft.facility_id) ?? null);
  const badWeight = $derived(Number.isNaN(parseKg(weight)));

  onDestroy(() => added.forEach(releasePhoto));

  const pickSpecies = (s: string) => {
    if (s !== draft.species) draft.animal_type = "";
    draft.species = s;
  };
  const pickType = (t: string) => {
    draft.animal_type = draft.animal_type === t ? "" : t;
    draft.sex = sexOfType(draft.animal_type) ?? draft.sex;
  };

  const addPhotos = async (e: Event) => {
    const input = e.currentTarget as HTMLInputElement;
    const files = [...(input.files ?? [])].slice(0, MAX_PHOTOS - kept.length - added.length);
    input.value = "";
    let first = !saved && !added.length;
    // nacheinander: mehrere große Fotos zugleich sprengen am Handy den Speicher
    for (const [i, file] of files.entries()) {
      busy = `Foto ${i + 1} von ${files.length} wird vorbereitet …`;
      try {
        const photo = await preparePhoto(file);
        added = [...added, photo];
        // Angaben aus dem ersten Foto übernehmen, aber nichts überschreiben, was schon gesetzt ist
        if (first && photo.taken) {
          draft.harvested_on = photo.taken.day;
          draft.harvested_at = photo.taken.time;
          first = false;
        }
        if (photo.position && !found) {
          found = photo.position;
          toasts.message("Fundort aus dem Foto übernommen – bitte auf der Karte prüfen");
        }
      } catch (err) {
        toasts.error(err);
      }
    }
    busy = "";
  };
  const drop = (photo: PreparedPhoto) => {
    releasePhoto(photo);
    added = added.filter((p) => p !== photo);
  };

  const save = async (e: Event) => {
    e.preventDefault();
    if (busy || badWeight) return;
    busy = "Wird gespeichert …";
    try {
      const body: HarvestInput = {
        ...draft, harvested_at: draft.harvested_at || null, dressed_weight_g: parseKg(weight), place: facility ? "" : draft.place,
        lat: found?.lat ?? null, lon: found?.lon ?? null,
        shot_lat: facility ? null : (shot?.lat ?? null), shot_lon: facility ? null : (shot?.lon ?? null),
      };
      const row = saved ? await api.updateHarvest(territoryId, saved.id, body) : await api.createHarvest(territoryId, body);
      saved = row;
      for (const id of removed) {
        await api.deletePhoto(territoryId, id);
        saved = { ...saved, photos: saved.photos.filter((p) => p.id !== id) };
      }
      removed = [];
      const total = added.length;
      while (added.length) {
        busy = `Foto ${total - added.length + 1} von ${total} wird hochgeladen …`;
        const photo = added[0];
        const { id } = await api.addPhoto(territoryId, saved.id, photo.image);
        saved = { ...saved, photos: [...saved.photos, { id }] };
        drop(photo);
      }
      onsaved(saved);
    } catch (err) {
      toasts.error(err);
      if (saved && added.length) toasts.message("Das Stück ist gespeichert, aber noch nicht alle Fotos. Bitte noch einmal speichern.");
    } finally {
      busy = "";
    }
  };
  const remove = async () => {
    if (!saved || !confirm("Dieses Stück mit allen Fotos löschen?")) return;
    busy = "Wird gelöscht …";
    try {
      await api.deleteHarvest(territoryId, saved.id);
      ondeleted(saved.id);
    } catch (err) {
      toasts.error(err);
    } finally {
      busy = "";
    }
  };
  // ist beim Speichern etwas schiefgegangen, kennt die Liste das neue Stück noch nicht
  const cancel = () => (saved && saved !== entry ? onsaved(saved) : oncancel());
</script>

<form class="card card-body mb-3" onsubmit={save}>
  <h2 class="h6">{entry ? "Stück bearbeiten" : "Neues Stück"}</h2>

  <div class="wt-photos mb-1">
    {#each kept as p (p.id)}
      <div><img src={photoUrl(territoryId, p.id, true)} alt="Foto" /><button type="button" class="btn btn-sm btn-light" aria-label="Foto entfernen" onclick={() => (removed = [...removed, p.id])}><Icon icon="close" /></button></div>
    {/each}
    {#each added as p (p.url)}
      <div><img src={p.url} alt="Neues Foto" /><button type="button" class="btn btn-sm btn-light" aria-label="Foto entfernen" onclick={() => drop(p)}><Icon icon="close" /></button></div>
    {/each}
    {#if kept.length + added.length < MAX_PHOTOS}
      <label class="btn btn-outline-secondary"><Icon icon="add_a_photo" /><span class="small">Fotos</span><input type="file" class="visually-hidden" accept="image/*" multiple disabled={Boolean(busy)} onchange={addPhotos} /></label>
    {/if}
  </div>
  <p class="small text-secondary">Aus dem ersten Foto kommen Datum, Uhrzeit und Fundort, wenn sie im Bild stehen. Android entfernt den Ort bei der Fotoauswahl oft; dann unten setzen.</p>

  <fieldset class="mb-3">
    <legend class="form-label fs-6">Wildart</legend>
    <div class="wt-chips mb-2">{#each SPECIES as s (s)}<button type="button" class={["btn btn-sm", draft.species === s ? "btn-success" : "btn-outline-secondary"]} aria-pressed={draft.species === s} onclick={() => pickSpecies(s)}>{s}</button>{/each}</div>
    <input class="form-control" maxlength="200" autocomplete="off" aria-label="Wildart" required bind:value={draft.species} />
  </fieldset>
  <fieldset class="mb-3">
    <legend class="form-label fs-6">Altersklasse</legend>
    {#if types.length}<div class="wt-chips mb-2">{#each types as t (t)}<button type="button" class={["btn btn-sm", draft.animal_type === t ? "btn-success" : "btn-outline-secondary"]} aria-pressed={draft.animal_type === t} onclick={() => pickType(t)}>{t}</button>{/each}</div>
    {:else}<input class="form-control" maxlength="100" autocomplete="off" aria-label="Altersklasse" bind:value={draft.animal_type} />{/if}
  </fieldset>
  <div class="row g-2 mb-3">
    <div class="col-6 col-sm-3"><label class="form-label" for="ha-day">Datum</label><input id="ha-day" type="date" class="form-control" required bind:value={draft.harvested_on} /></div>
    <div class="col-6 col-sm-3"><label class="form-label" for="ha-time">Uhrzeit</label><input id="ha-time" type="time" class="form-control" bind:value={draft.harvested_at} /></div>
    <div class="col-6 col-sm-3"><label class="form-label" for="ha-sex">Geschlecht</label>
      <select id="ha-sex" class="form-select" bind:value={draft.sex}><option value={null}>unbekannt</option><option value="m">männlich</option><option value="w">weiblich</option></select></div>
    <div class="col-6 col-sm-3"><label class="form-label" for="ha-kg">Gewicht (kg)</label><input id="ha-kg" class={["form-control", { "is-invalid": badWeight }]} inputmode="decimal" autocomplete="off" placeholder="aufgebrochen" bind:value={weight} /></div>
  </div>
  <label class="form-label" for="ha-hunter">Erleger</label>
  <input id="ha-hunter" class="form-control mb-3" maxlength="200" autocomplete="off" bind:value={draft.hunter} />
  <label class="form-label" for="ha-place">Geschossen von</label>
  <select id="ha-place" class="form-select mb-2" bind:value={draft.facility_id}>
    <option value={null}>andere Stelle (Pirsch, Drückjagd …)</option>
    {#each facilities as f (f.id)}<option value={f.id}>{f.name}</option>{/each}
  </select>
  {#if !facility}<input class="form-control mb-2" maxlength="200" autocomplete="off" aria-label="Bezeichnung der Stelle" placeholder="Bezeichnung, z. B. Wiese am Bach" bind:value={draft.place} />{/if}
  <div class="mb-3">
    {#await import("./PositionPicker.svelte")}
      <div class="text-center py-5"><div class="spinner-border text-success" role="status" aria-label="Lädt"></div></div>
    {:then { default: PositionPicker }}
      <PositionPicker {boundary} {facilities} {facility} bind:shot bind:found />
    {:catch}
      <div class="alert alert-danger">Die Karte konnte nicht geladen werden.</div>
    {/await}
  </div>
  <label class="form-label" for="ha-note">Notiz</label>
  <textarea id="ha-note" class="form-control mb-3" rows="2" maxlength="2000" bind:value={draft.note}></textarea>
  <div class="form-check mb-3"><input id="ha-private" type="checkbox" class="form-check-input" bind:checked={draft.private} /><label class="form-check-label" for="ha-private">Von der Freigabe ausnehmen <span class="d-block small text-secondary">Nur du und die Administratoren sehen dieses Stück.</span></label></div>

  {#if busy}<p class="small"><span class="spinner-border spinner-border-sm text-success" aria-hidden="true"></span> {busy}</p>{/if}
  <div class="d-flex gap-2">
    <button class="btn btn-success" disabled={Boolean(busy) || badWeight}>Speichern</button>
    <button type="button" class="btn btn-outline-secondary" disabled={Boolean(busy)} onclick={cancel}>Abbrechen</button>
    {#if saved}<button type="button" class="btn btn-outline-danger ms-auto" disabled={Boolean(busy)} onclick={remove}>Löschen</button>{/if}
  </div>
</form>
