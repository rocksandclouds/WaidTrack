import { describe, expect, it } from "vitest";
import { byUrgency, dueInfo, packList, today } from "./tasks";
import type { Task } from "./types";

const task = (id: number, extra: Partial<Task>): Task => ({
  id, title: `A${id}`, facility_id: null, note: "", items: [], due_on: null, assignee_id: null, assignee_name: null, done_at: null, done_by_name: null, ...extra,
});

describe("Aufgaben", () => {
  it("beschreibt die Fälligkeit", () => {
    expect(today(new Date(2027, 0, 5, 0, 30))).toBe("2027-01-05");
    expect(dueInfo("2026-12-30", "2026-12-31")).toEqual({ text: "überfällig seit 30.12.2026", late: true, soon: false });
    expect(dueInfo("2026-12-31", "2026-12-31").text).toBe("heute fällig");
    expect(dueInfo("2027-01-01", "2026-12-31").text).toBe("morgen fällig");
    // über die Zeitumstellung hinweg
    expect(dueInfo("2027-04-03", "2027-03-27")).toEqual({ text: "bis 03.04.2027", late: false, soon: true });
    expect(dueInfo("2027-04-04", "2027-03-27").soon).toBe(false);
  });
  it("sortiert nach Dringlichkeit", () => {
    const list = [task(1, {}), task(2, { due_on: "2027-02-01" }), task(3, { due_on: "2027-01-01" })];
    expect(list.sort(byUrgency).map((t) => t.id)).toEqual([3, 2, 1]);
  });
  it("fasst Material und Werkzeug zusammen", () => {
    const list = packList([
      task(1, { items: [{ kind: "tool", name: "Säge", amount: "" }, { kind: "material", name: "Schrauben", amount: "20" }] }),
      task(2, { items: [{ kind: "tool", name: "säge", amount: "" }, { kind: "material", name: "schrauben ", amount: "10" }, { kind: "material", name: "Bretter", amount: "" }] }),
    ]);
    expect(list.tool).toEqual([{ name: "Säge", amounts: [], tasks: ["A1", "A2"] }]);
    expect(list.material).toEqual([{ name: "Bretter", amounts: [], tasks: ["A2"] }, { name: "Schrauben", amounts: ["20", "10"], tasks: ["A1", "A2"] }]);
  });
});
