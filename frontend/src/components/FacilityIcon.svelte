<script lang="ts">
  import { FACILITY_KINDS, facilitySvg } from "../core/facilities";
  import type { FacilityKind } from "../core/types";
  let { kind }: { kind: FacilityKind } = $props();
</script>

<!-- feste Zeichnungen aus facilities.ts, keine Eingaben -->
<span class="wt-kind wt-{FACILITY_KINDS[kind].group}">{@html facilitySvg(kind)}</span>
