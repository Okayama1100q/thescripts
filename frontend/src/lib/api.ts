const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("scripts-access-token");
}

export function setAuthSession(token: string, role: string, fullName: string, isDemo = false) {
  localStorage.setItem("scripts-access-token", token);
  localStorage.setItem("scripts-role", role);
  localStorage.setItem("scripts-name", fullName);
  localStorage.setItem("scripts-demo", isDemo ? "true" : "false");
}

export function clearAuthSession() {
  localStorage.removeItem("scripts-access-token");
  localStorage.removeItem("scripts-role");
  localStorage.removeItem("scripts-name");
  localStorage.removeItem("scripts-demo");
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      detail = json.detail || json.message || detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, res.status);
  }
  return res.json() as Promise<T>;
}
