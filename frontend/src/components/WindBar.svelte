<script lang="ts">
  import type { Wind, WindStep } from "../core/types";
  import { CALM, clock, compass, dayName, nearest, sittings } from "../core/wind";
  import Icon from "./Icon.svelte";

  let { wind, steps, step, now, onpick, onclose }: {
    wind: Wind;
    /** ab jetzt */
    steps: WindStep[];
    step: WindStep;
    now: number;
    onpick: (at: number) => void;
    onclose: () => void;
  } = $props();

  const label = $derived(step === steps[0] ? "Jetzt" : `${dayName(step.at, now)}, ${clock(step.at)}`);
</script>

<section class="card card-body mb-3 wt-wind" aria-label="Wind">
  <div class="d-flex align-items-center gap-3">
    <!-- Pfeil zeigt, wohin der Wind weht -->
    <svg viewBox="-12 -12 24 24" width="44" height="44" aria-hidden="true"><circle r="11.200" /><path d="M0 8V-7M-4.500-2.500 0-7.500 4.500-2.500" transform="rotate({(step.direction + 180) % 360})" /></svg>
    <div class="me-auto">
      <div><b>aus {compass(step.direction)}, {step.speed} km/h</b> <span class="text-secondary">Böen {step.gusts}</span></div>
      <div class="small text-secondary">{label}{step.speed < CALM ? " · schwach, dreht leicht" : ""}</div>
    </div>
    <button class="btn btn-sm btn-outline-secondary align-self-start" aria-label="Wind ausblenden" onclick={onclose}><Icon icon="close" /></button>
  </div>
  <input type="range" class="form-range mt-2" aria-label="Zeitpunkt" aria-valuetext={label} min="0" max={steps.length - 1} value={steps.indexOf(step)} oninput={(e) => onpick(steps[e.currentTarget.valueAsNumber].at)} />
  <div class="wt-chips">
    <button class={["btn btn-sm", step === steps[0] ? "btn-success" : "btn-outline-secondary"]} onclick={() => onpick(steps[0].at)}>Jetzt</button>
    {#each sittings(wind, now) as s (s.at)}
      <button class={["btn btn-sm", step === nearest(steps, s.at) ? "btn-success" : "btn-outline-secondary"]} title={clock(s.at)} onclick={() => onpick(s.at)}>{s.label}</button>
    {/each}
  </div>
  <details class="small text-secondary mt-2">
    <summary>Vorhersage: <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a> (CC BY 4.0), Daten des DWD</summary>
    Der Fächer auf der Karte zeigt, wohin deine Witterung zieht. Die Vorhersage hat ein Raster von rund 2 km, ab übermorgen ein gröberes: örtliche Hang- und Waldrandwinde sind nicht enthalten. „Grenzwertig“ heißt: knapp neben einer No-Go-Richtung oder so schwach, dass der Wind leicht dreht.
  </details>
</section>
