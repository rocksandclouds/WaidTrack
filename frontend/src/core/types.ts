export type Permission = "territory.edit" | "facilities.edit" | "tasks.edit" | "tasks.complete" | "harvest.record";

export interface MyTerritory {
  id: number;
  name: string;
  role: string;
  permissions: Permission[];
}

export interface Me {
  id: number;
  username: string;
  display_name: string;
  is_admin: boolean;
  totp_active: boolean;
  /** 2FA ist Pflicht, aber noch nicht eingerichtet */
  totp_missing: boolean;
  territories: MyTerritory[];
}

export interface SessionInfo {
  id: number;
  created_at: string;
  last_seen_at: string;
  ip: string;
  user_agent: string;
  current: boolean;
}

export interface MembershipInput {
  territory_id: number;
  role_id: number;
}

export interface UserInput {
  display_name: string;
  is_admin: boolean;
  active: boolean;
  memberships: MembershipInput[];
}

export interface UserInfo extends UserInput {
  id: number;
  username: string;
  has_password: boolean;
  totp_active: boolean;
  last_login_at: string | null;
}

export interface PasswordLink {
  path: string;
  hours: number;
}

export interface RoleInput {
  name: string;
  permissions: Permission[];
}

export interface Role extends RoleInput {
  id: number;
}

export interface Territory {
  id: number;
  name: string;
}

export interface AuditEntry {
  id: number;
  at: string;
  username: string;
  action: string;
  detail: string;
  ip: string;
}

export type TotpPolicy = "all" | "admins" | "none";

/** [lon, lat] wie in GeoJSON */
export type LonLat = [number, number];
/** Koordinaten eines GeoJSON-MultiPolygons: Teilflächen → Ringe (außen, Löcher) → Punkte */
export type Boundary = LonLat[][][];

export interface TerritoryMap extends Territory {
  boundary: Boundary | null;
}

/** Flurstück (Näherung, siehe waidtrack/parcels.py) */
export interface ParcelInfo {
  id: number;
  ha: number;
  /** Gruppe zum Abwählen; leer = Wald, Feld … */
  kind: ParcelKind | "";
}
export type ParcelKind = "home" | "farm" | "public" | "street";

export interface Parcel extends ParcelInfo {
  /** liegt sicher innerhalb */
  point: LonLat;
  shape: Boundary;
}

export interface ParcelStatus {
  loaded: { key: string; name: string; count: number; loaded_at: string; bytes: number; outdated: boolean }[];
  job: { key: string; name: string; step: "download" | "convert" | "done" | "failed"; percent: number; error: string } | null;
}

export type FacilityKind = "highseat" | "ladder" | "drive_stand" | "bait" | "salt" | "feeder" | "camera" | "other";

export interface FacilityInput {
  kind: FacilityKind;
  name: string;
  lat: number;
  lon: number;
  note: string;
  /** Ansitze: Windrichtungen (woher), bei denen man hier nicht sitzt; Sektoren siehe core/wind.ts */
  no_go: number[];
}

export interface WindStep {
  /** Unix-Zeit */
  at: number;
  /** woher, in Grad */
  direction: number;
  /** km/h */
  speed: number;
  gusts: number;
}

export interface Wind {
  /** halbstündlich */
  steps: WindStep[];
  sun: { rise: number; set: number }[];
  fetched_at: number;
}

export interface Facility extends FacilityInput {
  id: number;
}

export interface TaskItem {
  kind: "material" | "tool";
  name: string;
  /** frei: „2“, „3 m“ */
  amount: string;
}

export interface TaskInput {
  title: string;
  /** null = ganzes Revier */
  facility_id: number | null;
  note: string;
  items: TaskItem[];
  /** JJJJ-MM-TT */
  due_on: string | null;
  assignee_id: number | null;
}

export interface Task extends TaskInput {
  id: number;
  assignee_name: string | null;
  done_at: string | null;
  done_by_name: string | null;
}

export interface Member {
  id: number;
  display_name: string;
}

export interface Position {
  lat: number;
  lon: number;
}

export type Sex = "m" | "w";

export interface HarvestInput {
  species: string;
  sex: Sex | null;
  animal_type: string;
  /** JJJJ-MM-TT */
  harvested_on: string;
  /** HH:MM */
  harvested_at: string | null;
  hunter: string;
  /** Einrichtung, von der geschossen wurde */
  facility_id: number | null;
  place: string;
  /** Schussposition ohne Einrichtung */
  shot_lat: number | null;
  shot_lon: number | null;
  /** Fundort */
  lat: number | null;
  lon: number | null;
  dressed_weight_g: number | null;
  note: string;
  /** von der Freigabe ausgenommen */
  private: boolean;
}

export interface Harvest extends HarvestInput {
  id: number;
  owner_id: number;
  owner_name: string;
  photos: { id: number }[];
}
