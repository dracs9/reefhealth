/**
 * API client. All calls go same-origin through the /api rewrite.
 *
 * The access token lives in memory only. On a 401 the client makes one
 * silent refresh (the httpOnly refresh cookie rides along automatically) and
 * retries; concurrent 401s share a single refresh request.
 */
import type { Session } from "./types";

export const API = "/api";

export class ApiError extends Error {
  status: number;
  fields: Record<string, string>;
  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

let accessToken: string | null = null;
let refreshing: Promise<Session | null> | null = null;
const listeners = new Set<(s: Session | null) => void>();

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function onSessionChange(fn: (s: Session | null) => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Turn a FastAPI error body into a message plus per-field messages. */
async function toError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON body */
  }
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const d of detail as { loc?: (string | number)[]; msg?: string }[]) {
      const field = String(d.loc?.[d.loc.length - 1] ?? "form");
      fields[field] = (d.msg ?? "Invalid value").replace(/^Value error, /, "");
    }
    return new ApiError(res.status, Object.values(fields)[0] ?? "Please check the form.", fields);
  }
  if (typeof detail === "string") return new ApiError(res.status, detail);
  if (res.status === 429) return new ApiError(429, "Too many attempts. Wait a minute and try again.");
  return new ApiError(res.status, `Request failed (${res.status}).`);
}

export async function refreshSession(): Promise<Session | null> {
  if (!refreshing) {
    refreshing = (async () => {
      const res = await fetch(`${API}/auth/refresh`, { method: "POST", credentials: "same-origin" });
      const session = res.ok ? ((await res.json()) as Session) : null;
      setAccessToken(session?.access_token ?? null);
      listeners.forEach((fn) => fn(session));
      return session;
    })().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

type Opts = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit; raw?: boolean };

async function request(path: string, opts: Opts, retry: boolean): Promise<Response> {
  const headers = new Headers(opts.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let body = opts.body;
  if (opts.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(opts.json);
  }
  const res = await fetch(`${API}${path}`, { ...opts, headers, body, credentials: "same-origin" });
  if (res.status === 401 && retry && !path.startsWith("/auth/")) {
    const session = await refreshSession();
    if (session) return request(path, opts, false);
  }
  return res;
}

export async function api<T = unknown>(path: string, opts: Opts = {}): Promise<T> {
  const res = await request(path, opts, true);
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Fetch a binary resource with auth and return an object URL. */
export async function apiBlobUrl(path: string): Promise<string> {
  const res = await request(path, {}, true);
  if (!res.ok) throw await toError(res);
  return URL.createObjectURL(await res.blob());
}

/** Fetch an authenticated file and save it, using the server's filename when given. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const res = await request(path, {}, true);
  if (!res.ok) throw await toError(res);
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Browser upload (S3 presigned POST or the local fallback) with progress. */
export function uploadWithProgress(
  url: string,
  fields: Record<string, string>,
  file: File,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    Object.entries(fields).forEach(([k, v]) => form.append(k, v));
    form.append("file", file);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new ApiError(xhr.status, "The upload was rejected by storage. Please try again."));
    xhr.onerror = () => reject(new ApiError(0, "Network error during upload. Check your connection."));
    xhr.onabort = () => reject(new ApiError(0, "Upload cancelled."));
    signal?.addEventListener("abort", () => xhr.abort());
    xhr.send(form);
  });
}
