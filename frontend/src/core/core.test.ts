import { describe, expect, it } from "vitest";
import { errorText } from "./api";
import { deviceName, formatDateTime } from "./format";

describe("errorText", () => {
  it("liest Text und Listen", () => {
    expect(errorText({ detail: "Nein" }, 409)).toBe("Nein");
    expect(errorText({ detail: [{ msg: "Value error, Je Revier nur eine Rolle" }] }, 422)).toBe("Je Revier nur eine Rolle");
    expect(errorText(null, 502)).toBe("Serverfehler (502)");
  });
});

describe("format", () => {
  it("erkennt Geräte", () => {
    expect(deviceName("Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36")).toBe("Chrome auf Android");
    expect(deviceName("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile Safari/604.1")).toBe("Safari auf iPhone");
    expect(deviceName("curl/8")).toBe("Unbekanntes Gerät");
  });
  it("zeigt fehlende Zeiten", () => expect(formatDateTime(null)).toBe("nie"));
});
