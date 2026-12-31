import type { FacilityKind } from "./types";

interface KindInfo {
  label: string;
  /** Farbgruppe des Pins */
  group: "stand" | "food" | "tech";
  /** Inhalt eines 24×24-SVGs (Linien in currentColor) */
  icon: string;
}

export const FACILITY_KINDS: Record<FacilityKind, KindInfo> = {
  highseat: {
    label: "Kanzel", group: "stand",
    icon: '<path d="M5 5.5 12 2l7 3.5M6 5v7.5h12V5M6 7.5h12M8 12.500 5.500 22M16 12.500 18.500 22M7 17h10M8 12.500 17.200 17M16 12.500 6.800 17"/>',
  },
  ladder: {
    label: "Leiter", group: "stand",
    icon: '<path d="M7 22 11 3M13 22 17 3M8 17.500h6M9 13h6M10 8.500h6M11 5h9M20 5v5M17 8.500h3"/>',
  },
  drive_stand: {
    label: "Drückjagdbock", group: "stand",
    icon: '<path d="M5 6h14M5 10h14M5 6v8M19 6v8M4 14h16M6 14 4.500 22M18 14l1.500 8M9 14v8M15 14v8M9 17.500h6"/>',
  },
  bait: {
    label: "Kirrung", group: "food",
    icon: '<path d="M12 2.500c3.200 2.500 4 6 4 9.500s-1.300 7-4 7-4-3.500-4-7 .8-7 4-9.500zM8.200 9h7.600M8 13h8M12 3v16M12 22c-4 0-6.500-2.500-7-7.500M12 22c4 0 6.500-2.500 7-7.500"/>',
  },
  salt: {
    label: "Salzlecke", group: "food",
    icon: '<path d="M7.500 3h9v7h-9zM10.500 10v12M13.500 10v12M7 22h10M10 5.500h.01M13.500 7.500h.01"/>',
  },
  feeder: {
    label: "Fütterung", group: "food",
    icon: '<path d="M2.500 8 12 2.500 21.500 8M5 7v15M19 7v15M5 12l7 7 7-7M8.500 12v3.200M12 12v6.500M15.500 12v3.200M5 12h14"/>',
  },
  camera: {
    label: "Wildkamera", group: "tech",
    icon: '<path d="M6 3h12v18H6zM12 13.500a3.200 3.200 0 1 0 0-6.400 3.200 3.200 0 0 0 0 6.400zM9 17.500h.01M12 17.500h.01M15 17.500h.01M3 8h3M18 8h3M3 16h3M18 16h3"/>',
  },
  other: { label: "Sonstiges", group: "tech", icon: '<path d="M12 3l2.700 5.600 6.100.8-4.500 4.200 1.100 6.100L12 16.800l-5.400 2.900 1.100-6.100L3.200 9.400l6.100-.8z"/>' },
};

export const FACILITY_KIND_KEYS = Object.keys(FACILITY_KINDS) as FacilityKind[];

export const facilitySvg = (kind: FacilityKind): string =>
  `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${FACILITY_KINDS[kind].icon}</svg>`;
