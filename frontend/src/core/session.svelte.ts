import { api, setSignedOutHandler } from "./api";
import type { Me, Permission } from "./types";

/** Angemeldeter Benutzer und aktuelles Revier */
class Session {
  /** undefined = wird noch geladen */
  user = $state<Me | null | undefined>(undefined);
  error = $state("");

  /** Version 1 kennt nur ein Revier; für mehrere hier die Auswahl ergänzen */
  territory = $derived(this.user?.territories[0] ?? null);

  constructor() {
    setSignedOutHandler(() => (this.user = null));
  }

  async load() {
    this.error = "";
    try {
      this.user = await api.me();
    } catch (e) {
      this.error = (e as Error).message;
    }
  }

  async logout() {
    await api.logout();
    this.user = null;
  }

  /** nur zum Ausblenden von Knöpfen – geprüft wird auf dem Server */
  can(permission: Permission): boolean {
    return this.territory?.permissions.includes(permission) ?? false;
  }
}

export const session = new Session();
