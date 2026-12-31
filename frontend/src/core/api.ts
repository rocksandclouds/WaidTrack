import type {
  AuditEntry, Boundary, Facility, FacilityInput, Harvest, HarvestInput, Me, Member, Parcel, ParcelInfo, ParcelKind, ParcelStatus, PasswordLink, Permission, Role, RoleInput, SessionInfo, Territory, TerritoryMap,
  Task, TaskInput, TotpPolicy, UserInfo, UserInput, Wind,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Fehlertext aus der Antwort; Eingabefehler von FastAPI kommen als Liste */
export const errorText = (body: unknown, status: number): string => {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d: { msg?: string }) => (d.msg ?? "").replace(/^Value error, /, "")).join("; ") || "Eingabe ungültig";
  }
  return `Serverfehler (${status})`;
};

/** wird gerufen, wenn die Sitzung abgelaufen ist */
let onSignedOut: () => void = () => {};
export const setSignedOutHandler = (fn: () => void) => (onSignedOut = fn);

const request = async <T>(method: string, path: string, body?: unknown): Promise<T> => {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      // X-WaidTrack: CSRF-Schutz, siehe web/middleware.py
      headers: { "X-WaidTrack": "1", ...(body === undefined ? {} : { "Content-Type": body instanceof Blob ? body.type : "application/json" }) },
      body: body === undefined || body instanceof Blob ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Keine Verbindung zum Server");
  }
  if (res.status === 204) return undefined as T;
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && path !== "/auth/login") onSignedOut();
    throw new ApiError(res.status, errorText(data, res.status));
  }
  return data as T;
};

const get = <T>(path: string) => request<T>("GET", path);
const post = <T = void>(path: string, body?: unknown) => request<T>("POST", path, body);
const put = <T>(path: string, body: unknown) => request<T>("PUT", path, body);
const del = (path: string) => request<void>("DELETE", path);

/** Adresse eines Fotos der Strecke, thumb = Vorschaubild */
export const photoUrl = (territoryId: number, photoId: number, thumb = false): string =>
  `/api/territories/${territoryId}/harvest/photos/${photoId}.jpg${thumb ? "?thumb=true" : ""}`;

export const api = {
  me: () => get<{ user: Me | null }>("/auth/me").then((r) => r.user),
  login: (username: string, password: string, code: string) =>
    post<{ status: "ok" | "code_required" }>("/auth/login", { username, password, code }).then((r) => r.status),
  logout: () => post("/auth/logout"),
  linkInfo: (token: string) => post<{ username: string; display_name: string }>("/auth/link", { token }),
  acceptLink: (token: string, password: string) => post("/auth/link/accept", { token, password }),
  changePassword: (current: string, next: string, code: string) =>
    post("/auth/password", { current, new: next, code }),
  startTotp: (password: string, code: string) =>
    post<{ secret: string; uri: string }>("/auth/totp/start", { password, code }),
  confirmTotp: (code: string) =>
    post<{ recovery_codes: string[] }>("/auth/totp/confirm", { code }).then((r) => r.recovery_codes),
  sessions: () => get<SessionInfo[]>("/auth/sessions"),
  endSession: (id: number) => del(`/auth/sessions/${id}`),

  territory: (id: number) => get<TerritoryMap>(`/territories/${id}`),
  saveBoundary: (id: number, boundary: Boundary | null) => put<TerritoryMap>(`/territories/${id}/boundary`, { boundary }),
  parcels: (id: number, box: { getWest(): number; getSouth(): number; getEast(): number; getNorth(): number }) =>
    get<Parcel[]>(`/territories/${id}/parcels?west=${box.getWest()}&south=${box.getSouth()}&east=${box.getEast()}&north=${box.getNorth()}`),
  parcelsByKind: (id: number, boundary: Boundary, kinds: ParcelKind[]) =>
    post<ParcelInfo[]>(`/territories/${id}/parcels/by-kind`, { boundary, kinds }),
  mergeParcels: (id: number, body: { boundary: Boundary | null; add: number[]; remove: number[]; snap: boolean }) =>
    post<{ boundary: Boundary | null }>(`/territories/${id}/parcels/merge`, body).then((r) => r.boundary),
  facilities: (id: number) => get<Facility[]>(`/territories/${id}/facilities`),
  createFacility: (id: number, f: FacilityInput) => post<Facility>(`/territories/${id}/facilities`, f),
  updateFacility: (id: number, facilityId: number, f: FacilityInput) =>
    put<Facility>(`/territories/${id}/facilities/${facilityId}`, f),
  deleteFacility: (id: number, facilityId: number) => del(`/territories/${id}/facilities/${facilityId}`),

  wind: (id: number) => get<Wind>(`/territories/${id}/wind`),

  members: (id: number) => get<Member[]>(`/territories/${id}/members`),
  tasks: (id: number, done = false) => get<Task[]>(`/territories/${id}/tasks?done=${done}`),
  createTask: (id: number, t: TaskInput) => post<Task>(`/territories/${id}/tasks`, t),
  updateTask: (id: number, taskId: number, t: TaskInput) => put<Task>(`/territories/${id}/tasks/${taskId}`, t),
  completeTask: (id: number, taskId: number, done: boolean) => put<Task>(`/territories/${id}/tasks/${taskId}/done`, { done }),
  deleteTask: (id: number, taskId: number) => del(`/territories/${id}/tasks/${taskId}`),

  harvest: (id: number) => get<Harvest[]>(`/territories/${id}/harvest`),
  createHarvest: (id: number, h: HarvestInput) => post<Harvest>(`/territories/${id}/harvest`, h),
  updateHarvest: (id: number, harvestId: number, h: HarvestInput) => put<Harvest>(`/territories/${id}/harvest/${harvestId}`, h),
  deleteHarvest: (id: number, harvestId: number) => del(`/territories/${id}/harvest/${harvestId}`),
  addPhoto: (id: number, harvestId: number, image: Blob) => post<{ id: number }>(`/territories/${id}/harvest/${harvestId}/photos`, image),
  deletePhoto: (id: number, photoId: number) => del(`/territories/${id}/harvest/photos/${photoId}`),
  harvestShares: (id: number) => get<{ viewer_ids: number[] }>(`/territories/${id}/harvest/shares`).then((r) => r.viewer_ids),
  saveHarvestShares: (id: number, viewer_ids: number[]) => put<{ viewer_ids: number[] }>(`/territories/${id}/harvest/shares`, { viewer_ids }),

  users: () => get<UserInfo[]>("/admin/users"),
  createUser: (user: UserInput & { username: string }) =>
    post<{ user: UserInfo; link: PasswordLink }>("/admin/users", user),
  updateUser: (id: number, user: UserInput) => put<UserInfo>(`/admin/users/${id}`, user),
  deleteUser: (id: number) => del(`/admin/users/${id}`),
  userLink: (id: number) => post<PasswordLink>(`/admin/users/${id}/link`),
  resetTotp: (id: number) => post(`/admin/users/${id}/reset-totp`),
  permissions: () => get<{ key: Permission; label: string }[]>("/admin/permissions"),
  roles: () => get<Role[]>("/admin/roles"),
  createRole: (role: RoleInput) => post<Role>("/admin/roles", role),
  updateRole: (id: number, role: RoleInput) => put<Role>(`/admin/roles/${id}`, role),
  deleteRole: (id: number) => del(`/admin/roles/${id}`),
  territories: () => get<Territory[]>("/admin/territories"),
  renameTerritory: (id: number, name: string) => put<Territory>(`/admin/territories/${id}`, { name }),
  settings: () => get<{ require_totp: TotpPolicy }>("/admin/settings"),
  saveSettings: (require_totp: TotpPolicy) => put<{ require_totp: TotpPolicy }>("/admin/settings", { require_totp }),
  parcelStatus: () => get<ParcelStatus>("/admin/parcels"),
  parcelDistricts: () => get<{ key: string; name: string }[]>("/admin/parcels/districts"),
  loadParcels: (key: string) => post<ParcelStatus>(`/admin/parcels/${key}`),
  deleteParcels: (key: string) => del(`/admin/parcels/${key}`),
  audit: (before?: number) => get<AuditEntry[]>(`/admin/audit${before === undefined ? "" : `?before=${before}`}`),
};
