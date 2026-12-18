const BASE = import.meta.env.VITE_API_URL ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// The token is kept per tab so it disappears when the tab closes.
export const session = {
  get token() {
    return sessionStorage.getItem("cp_token");
  },
  get role() {
    return sessionStorage.getItem("cp_role") ?? "viewer";
  },
  save(token: string, role: string) {
    sessionStorage.setItem("cp_token", token);
    sessionStorage.setItem("cp_role", role);
  },
  clear() {
    sessionStorage.clear();
  },
};

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (session.token) headers.set("Authorization", `Bearer ${session.token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the API. Is the backend running?");
  }
  if (res.status === 401 && session.token && !path.endsWith("/login")) {
    session.clear();
    location.reload();
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    throw new ApiError(res.status, typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  return body as T;
}
