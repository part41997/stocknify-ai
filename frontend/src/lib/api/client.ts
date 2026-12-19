import type { ApiErrorBody } from "@/types/api";
import { readMemoryToken, resolveApiUrl } from "@/lib/auth";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "http_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | undefined>;
  cache?: RequestCache;
};

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const absolute = resolveApiUrl(path);
  const url = absolute.startsWith("http")
    ? new URL(absolute)
    : new URL(absolute, typeof window === "undefined" ? "http://localhost:3000" : window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value) {
        url.searchParams.set(key, value);
      }
    }
  }
  return url.toString();
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = readMemoryToken();
  const response = await fetch(buildUrl(path, options.query), {
    method: options.method ?? "GET",
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
    cache: options.cache ?? "no-store",
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    try {
      const payload = (await response.json()) as ApiErrorBody;
      message = payload.error?.message ?? message;
      code = payload.error?.code ?? code;
    } catch {
      // Keep the fallback message when the body is not JSON.
    }
    if (response.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.assign("/login");
    }
    throw new ApiError(message, response.status, code);
  }

  return (await response.json()) as T;
}
