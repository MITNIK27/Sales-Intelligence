import { ApiError } from "@/api/client";

// How the page behaves while the server is slow to answer the access check. The aim: never show a
// dead end for a problem that usually clears by itself. The page keeps trying, says honestly what
// is happening, and carries on by itself the moment the server answers.

// One attempt may take this long before it is abandoned and tried again on a fresh request. The
// server may need up to 10 s on its first check, to fetch Google's sign-in keys.
export const ATTEMPT_TIMEOUT_MS = 20000;

// A failure worth trying again: no answer at all (status 0) or the server's own "not now" (5xx).
// 401 and 403 are real answers about the person, never retried.
export function isTransient(err: unknown): boolean {
  if (err instanceof ApiError) return err.status === 0 || err.status >= 500;
  return err instanceof TypeError;
}

// Pause before the next attempt: 2 s, 4 s, 8 s, then every 15 s for as long as it takes.
export function retryDelayMs(attempt: number): number {
  return Math.min(15000, 2000 * 2 ** attempt);
}

export const SLOW_NOTICE =
  "Connecting to the server. This is taking a little longer than usual.";
export const LONG_NOTICE =
  "The server is slow to answer. We are still trying and will carry on automatically, so you do not need to reload.";
export const VERY_LONG_NOTICE =
  "We still cannot reach the server. We keep trying. If this carries on, tell the Sales Intelligence team.";

// What to tell the person after this long. Nothing at first, so a normal quick load shows no text.
export function progressMessage(elapsedMs: number): string | null {
  if (elapsedMs < 8000) return null;
  if (elapsedMs < 40000) return SLOW_NOTICE;
  if (elapsedMs < 180000) return LONG_NOTICE;
  return VERY_LONG_NOTICE;
}

export type Checked<T> =
  | { ok: true; value: T }
  | { ok: false; error: unknown }
  | { ok: false; cancelled: true };

interface CheckOptions<T> {
  attempt: () => Promise<T>;
  // false once a newer check has begun (signed out, or in as someone else): stop quietly.
  isCurrent: () => boolean;
  // Called after each failed try that will be retried, with what to tell the person (or null).
  onWaiting: (message: string | null) => void;
  patient: boolean;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
}

// Runs the access check. Patient: a slow or unreachable server is retried for as long as it takes;
// anything else, or an impatient call, returns the first failure.
export async function checkAccess<T>(
  opts: CheckOptions<T>,
): Promise<Checked<T>> {
  const sleep =
    opts.sleep ??
    ((ms: number) => new Promise<void>((r) => window.setTimeout(r, ms)));
  const now = opts.now ?? Date.now;
  const began = now();
  for (let attempt = 0; ; attempt++) {
    try {
      const value = await opts.attempt();
      return opts.isCurrent()
        ? { ok: true, value }
        : { ok: false, cancelled: true };
    } catch (error) {
      if (!opts.isCurrent()) return { ok: false, cancelled: true };
      if (!opts.patient || !isTransient(error)) return { ok: false, error };
      opts.onWaiting(progressMessage(now() - began));
      await sleep(retryDelayMs(attempt));
      if (!opts.isCurrent()) return { ok: false, cancelled: true };
    }
  }
}
