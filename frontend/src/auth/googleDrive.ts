import { HOSTED_DOMAIN } from "@/auth/firebase";

// Read-only Google Drive for Drive checks (DRIVE_ACCESS=user, ADR 0021). A person allows it once, in
// Google's own window; the window hands back a one-time code, which the server turns into a lasting
// read-only permission and keeps (encrypted). After that their checks never open the window again,
// signing out included. Nothing is kept in the browser. The server refuses a permission given to
// another app, by another account, or for more than reading. A governance check keeps these scopes
// the same as the server's.
export const DRIVE_READ_SCOPES = [
  "https://www.googleapis.com/auth/drive.readonly",
  "https://www.googleapis.com/auth/spreadsheets.readonly",
  "https://www.googleapis.com/auth/presentations.readonly",
];

const SCRIPT_URL = "https://accounts.google.com/gsi/client";

type CodeResponse = { code?: string; error?: string };
type CodeClient = { requestCode: () => void };
type GoogleAccounts = {
  oauth2: {
    initCodeClient: (config: {
      client_id: string;
      scope: string;
      ux_mode: "popup";
      hd?: string;
      login_hint?: string;
      callback: (response: CodeResponse) => void;
      error_callback?: (error: { type?: string }) => void;
    }) => CodeClient;
  };
};

function accounts(): GoogleAccounts | null {
  const google = (
    window as unknown as { google?: { accounts?: GoogleAccounts } }
  ).google;
  return google?.accounts ?? null;
}

let loading: Promise<void> | null = null;

// Google's script, loaded ahead of the click: the window must open straight from the click, or the
// browser blocks it.
export function loadGoogleScript(): Promise<void> {
  if (accounts()) return Promise.resolve();
  if (!loading) {
    loading = new Promise<void>((resolve, reject) => {
      const script = document.createElement("script");
      script.src = SCRIPT_URL;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        loading = null;
        reject(
          new Error("Google's sign-in could not be loaded. Reload the page."),
        );
      };
      document.head.appendChild(script);
    });
  }
  return loading;
}

const WINDOW_ERRORS: Record<string, string> = {
  popup_closed: "The Google window was closed before Drive was allowed.",
  popup_failed_to_open:
    "The browser blocked the Google window. Allow pop-ups for this site and try again.",
};

// Opens Google's window and resolves with the one-time code. Call it straight from a click.
export function askDrivePermission(
  clientId: string,
  email: string | null,
): Promise<string> {
  const google = accounts();
  if (!google) {
    return Promise.reject(
      new Error("Google is still loading. Press Check again in a moment."),
    );
  }
  return new Promise<string>((resolve, reject) => {
    const client = google.oauth2.initCodeClient({
      client_id: clientId,
      // Who the person is (the server checks it is their own account), and reading only.
      scope: ["openid", "email", ...DRIVE_READ_SCOPES].join(" "),
      ux_mode: "popup",
      hd: HOSTED_DOMAIN,
      ...(email ? { login_hint: email } : {}),
      callback: (response) => {
        if (response.code) resolve(response.code);
        else reject(new Error("Drive was not allowed in the Google window."));
      },
      error_callback: (error) =>
        reject(
          new Error(
            WINDOW_ERRORS[error.type ?? ""] ??
              "The Google window did not finish. Try again.",
          ),
        ),
    });
    client.requestCode();
  });
}
