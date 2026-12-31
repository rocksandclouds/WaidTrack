<script lang="ts">
  import type { MaterialIcon } from "material-icons";
  let { icon }: { icon: MaterialIcon } = $props();
</script>

<span class="material-icons" aria-hidden="true">{icon}</span>

<style>
  span {
    font-size: 1.4em;
    line-height: 1;
    vertical-align: -0.25em;
  }
</style>
