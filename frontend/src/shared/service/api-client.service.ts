export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.name = 'ApiError'; this.status = status; }
}

const WRITE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
export const apiClient = {
  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const method = (init.method || 'GET').toUpperCase();
    const headers = new Headers(init.headers);
    if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
    if (WRITE_METHODS.has(method)) {
      const csrf = document.querySelector<HTMLMetaElement>('meta[name="csrf-token"]')?.content;
      if (csrf) headers.set('X-CSRF-Token', csrf);
      headers.set('Idempotency-Key', crypto.randomUUID());
    }
    const response = await fetch(path.startsWith('/api/') ? path : `/api/v1${path}`, { ...init, method, headers, credentials: 'same-origin' });
    const raw = await response.text();
    let body: unknown = null;
    if (raw) { try { body = JSON.parse(raw); } catch { body = raw; } }
    if (!response.ok) {
      const detail = typeof body === 'object' && body !== null && 'detail' in body ? String((body as {detail: unknown}).detail) : `Error HTTP ${response.status}`;
      throw new ApiError(detail, response.status);
    }
    return body as T;
  },
  get<T>(path: string) { return this.request<T>(path); },
  post<T>(path: string, body: unknown) { return this.request<T>(path, { method: 'POST', body: JSON.stringify(body) }); },
  put<T>(path: string, body: unknown) { return this.request<T>(path, { method: 'PUT', body: JSON.stringify(body) }); },
  delete<T>(path: string) { return this.request<T>(path, { method: 'DELETE' }); },
};
