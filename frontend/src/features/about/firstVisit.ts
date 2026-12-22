// The guide on a person's first visit: everyone, including people who signed up before the guide
// existed, lands on About SI once, with a short welcome, and never again. The server remembers it
// per person (users.guide_seen_at), so a new computer or browser does not bring it back.

export const GUIDE_PATH = "/about";
// Set in this tab as soon as the welcome shows, so moving on before the server has answered does
// not bounce the person back to the guide.
const SHOWN_KEY = "si.guide.shown";

export function needsGuide(
  guideSeenAt: string | null | undefined,
  pathname: string,
  shownInThisTab: boolean,
): boolean {
  return guideSeenAt == null && !shownInThisTab && pathname !== GUIDE_PATH;
}

// Where the person was going stays in the address, so the welcome can take them on to it.
export function guideLink(from: string): string {
  const params = new URLSearchParams({ welcome: "1" });
  if (safeNext(from) && from !== "/") params.set("next", from);
  return `${GUIDE_PATH}?${params.toString()}`;
}

// Only a path inside this app: never another site ("//x", "https://x").
export function safeNext(value: string | null | undefined): string | null {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return null;
  if (value === GUIDE_PATH || value.startsWith(`${GUIDE_PATH}?`)) return null;
  return value;
}

export function shownInThisTab(): boolean {
  try {
    return window.sessionStorage.getItem(SHOWN_KEY) === "1";
  } catch {
    return false;
  }
}

export function markShownInThisTab(): void {
  try {
    window.sessionStorage.setItem(SHOWN_KEY, "1");
  } catch {
    // Storage switched off: the server's record still stops it next time.
  }
}
