const dateTime = new Intl.DateTimeFormat("de-DE", { dateStyle: "medium", timeStyle: "short" });

export const formatDateTime = (iso: string | null): string => (iso ? dateTime.format(new Date(iso)) : "nie");

/** „Firefox auf Android“ statt der ganzen Browserkennung */
export const deviceName = (ua: string): string => {
  const browser = /Edg\//.test(ua) ? "Edge" : /Firefox\/|FxiOS/.test(ua) ? "Firefox" : /Chrome\/|CriOS/.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "";
  const system = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "";
  return browser && system ? `${browser} auf ${system}` : browser || system || "Unbekanntes Gerät";
};
