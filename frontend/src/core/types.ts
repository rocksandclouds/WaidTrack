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
