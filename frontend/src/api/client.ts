/**
 * Fetch wrapper with token handling.
 *
 * Tokens live in localStorage. That is a deliberate trade for this build: it
 * keeps the SPA stateless against a separately-deployed API, at the cost of XSS
 * exposure that httpOnly cookies would avoid. If this ever carries real patient
 * data, move to cookies plus CSRF protection.
 *
 * A 401 triggers exactly one refresh attempt, and concurrent 401s share it, so
 * a page that fires six queries at once does not burn six refresh tokens
 * (refresh rotates server-side, so the other five would fail).
 */

const BASE = import.meta.env.VITE_API_URL ?? "/api/v1";
const ngrokDomain = /^https:\/\/[^/]+\.(?:ngrok-free\.dev|ngrok-free\.app)(?:\/|$)/i.test(BASE);

function apiHeaders(initial?: HeadersInit): Headers {
  const headers = new Headers(initial);
  if (ngrokDomain) headers.set("ngrok-skip-browser-warning", "true");
  return headers;
}

/** Absolute URL for a path the API returns, such as "/media/abc.jpg". */
export function apiUrl(path: string | null | undefined): string | undefined {
  return path ? `${BASE}${path}` : undefined;
}

const ACCESS_KEY = "gs.access";
const REFRESH_KEY = "gs.refresh";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const tokens = {
  get access() {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh: string) {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

let refreshing: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  const token = tokens.refresh;
  if (!token) return false;

  const response = await fetch(`${BASE}/auth/refresh`, {
    method: "POST",
    headers: apiHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ refresh_token: token }),
  });
  if (!response.ok) {
    tokens.clear();
    return false;
  }
  const body = await response.json();
  tokens.set(body.access_token, body.refresh_token);
  return true;
}

/** Share one in-flight refresh across every concurrent 401. */
function refreshOnce(): Promise<boolean> {
  refreshing ??= refreshTokens().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function parseError(response: Response): Promise<ApiError> {
  let detail: unknown;
  let message = response.statusText || `Request failed (${response.status})`;
  try {
    const body = await response.json();
    detail = body?.detail ?? body;
    if (typeof body?.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      // FastAPI validation errors arrive as a list; surface the first message
      // rather than "[object Object]".
      message = body.detail[0].msg;
    }
  } catch {
    /* no JSON body */
  }
  return new ApiError(response.status, message, detail);
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Skip the Authorization header (login, register, refresh). */
  anonymous?: boolean;
  /** Return the raw Response instead of parsed JSON (file downloads). */
  raw?: boolean;
}

export async function request<T = unknown>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { body, anonymous, raw, headers, ...rest } = options;

  const send = async (): Promise<Response> => {
    const finalHeaders = apiHeaders(headers);
    if (!anonymous && tokens.access) {
      finalHeaders.set("Authorization", `Bearer ${tokens.access}`);
    }

    let payload: BodyInit | undefined;
    if (body instanceof FormData) {
      // Let the browser set the multipart boundary.
      payload = body;
    } else if (body !== undefined) {
      finalHeaders.set("Content-Type", "application/json");
      payload = JSON.stringify(body);
    }

    return fetch(`${BASE}${path}`, { ...rest, headers: finalHeaders, body: payload });
  };

  let response = await send();

  if (response.status === 401 && !anonymous && tokens.refresh) {
    if (await refreshOnce()) {
      response = await send();
    }
  }

  if (!response.ok) throw await parseError(response);

  if (raw) return response as unknown as T;
  if (response.status === 204) return undefined as T;

  const type = response.headers.get("content-type") ?? "";
  return (type.includes("application/json")
    ? await response.json()
    : await response.text()) as T;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "POST", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "DELETE" }),
};

/** Authenticated blob URL, for <img src> on protected scan images. */
export async function authedObjectUrl(path: string): Promise<string> {
  const response = await request<Response>(path, { raw: true });
  return URL.createObjectURL(await response.blob());
}

export { BASE as API_BASE };
