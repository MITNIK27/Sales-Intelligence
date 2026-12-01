/// <reference types="vite/client" />

// Firebase web settings for sign-in (Phase 9), from frontend/.env.local (see .env.example).
interface ImportMetaEnv {
  readonly VITE_FIREBASE_API_KEY?: string;
  readonly VITE_FIREBASE_AUTH_DOMAIN?: string;
  readonly VITE_FIREBASE_PROJECT_ID?: string;
  readonly VITE_FIREBASE_APP_ID?: string;
  // The API's own address when it is not on the same site (no trailing /api). Unset locally.
  readonly VITE_API_ORIGIN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
