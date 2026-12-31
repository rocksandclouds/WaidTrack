<script lang="ts">
  import { SECTORS } from "../core/wind";

  /** Auswahl der No-Go-Sektoren, wie auf der Karte: Norden oben */
  let { value = $bindable() }: { value: number[] } = $props();

  const point = (deg: number, r: number) => {
    const a = (deg * Math.PI) / 180;
    return `${(r * Math.sin(a)).toFixed(2)} ${(-r * Math.cos(a)).toFixed(2)}`;
  };
  const wedge = (i: number) => {
    const a = i * 22.5 - 11.25;
    const b = a + 22.5;
    return `M${point(a, 28)}L${point(a, 82)}A82 82 0 0 1 ${point(b, 82)}L${point(b, 28)}A28 28 0 0 0 ${point(a, 28)}Z`;
  };
  const toggle = (i: number) => (value = value.includes(i) ? value.filter((s) => s !== i) : [...value, i].sort((a, b) => a - b));
</script>

<svg class="wt-rose" viewBox="-104 -104 208 208" role="group" aria-label="No-Go-Wind: Richtung, aus der der Wind kommt">
  {#each SECTORS as name, i (name)}
    <path
      d={wedge(i)} role="checkbox" tabindex="0" aria-label="Wind aus {name}" aria-checked={value.includes(i)}
      onclick={() => toggle(i)}
      onkeydown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(i); } }}
    />
    {#if i % 2 === 0}
      <text x={94 * Math.sin((i * Math.PI) / 8)} y={-94 * Math.cos((i * Math.PI) / 8)} class={{ main: i % 4 === 0 }}>{name}</text>
    {/if}
  {/each}
</svg>
