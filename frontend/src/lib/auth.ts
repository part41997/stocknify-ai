export type SessionState = {
  authenticated: boolean;
  username: string | null;
  accessToken: string | null;
};

const TOKEN_KEY = "stocknify.session.token";

export function readMemoryToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function writeMemoryToken(token: string | null): void {
  if (typeof window === "undefined") {
    return;
  }
  if (token) {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  } else {
    window.sessionStorage.removeItem(TOKEN_KEY);
  }
}

export function apiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api/v1";
}

export function resolveApiUrl(path: string): string {
  const base = apiBaseUrl().replace(/\/$/, "");
  const suffix = path.replace(/^\//, "");
  if (base.startsWith("/")) {
    return `${base}/${suffix}`;
  }
  return new URL(suffix, `${base}/`).toString();
}
