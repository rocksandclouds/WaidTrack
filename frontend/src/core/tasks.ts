import type { Task, TaskItem } from "./types";

/** heutiger Tag als JJJJ-MM-TT in der Zeitzone des Geräts */
export const today = (now = new Date()): string =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;

export const dueInfo = (due: string, day = today()): { text: string; late: boolean; soon: boolean } => {
  const days = Math.round((Date.parse(due) - Date.parse(day)) / 86_400_000);
  const date = due.split("-").reverse().join(".");
  if (days < 0) return { text: `überfällig seit ${date}`, late: true, soon: false };
  const text = days === 0 ? "heute fällig" : days === 1 ? "morgen fällig" : `bis ${date}`;
  return { text, late: false, soon: days <= 7 };
};

export const byUrgency = (a: Task, b: Task): number => (a.due_on ?? "9999").localeCompare(b.due_on ?? "9999") || a.id - b.id;

export interface PackEntry {
  name: string;
  /** Mengen je Aufgabe, ohne leere */
  amounts: string[];
  tasks: string[];
}

/** Material und Werkzeug mehrerer Aufgaben zusammengefasst; gleiche Namen nur einmal */
export const packList = (tasks: Task[]): Record<TaskItem["kind"], PackEntry[]> => {
  const result = { material: new Map<string, PackEntry>(), tool: new Map<string, PackEntry>() };
  for (const task of tasks) {
    for (const { kind, name, amount } of task.items) {
      const key = name.trim().toLocaleLowerCase("de");
      const entry = result[kind].get(key) ?? { name, amounts: [], tasks: [] };
      if (amount) entry.amounts.push(amount);
      if (!entry.tasks.includes(task.title)) entry.tasks.push(task.title);
      result[kind].set(key, entry);
    }
  }
  const sorted = (m: Map<string, PackEntry>) => [...m.values()].sort((a, b) => a.name.localeCompare(b.name, "de"));
  return { material: sorted(result.material), tool: sorted(result.tool) };
};
