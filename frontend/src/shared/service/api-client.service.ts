export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) { super(message); this.name = 'ApiError'; this.status = status; this.code = code; }
}

function serverError(body: unknown, status: number): { message: string; code?: string } {
  if (typeof body === 'object' && body !== null && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === 'string') return { message: detail };
    if (Array.isArray(detail)) {
      return { message: detail.map((item) => {
        if (typeof item !== 'object' || item === null) return String(item);
        const error = item as { loc?: unknown[]; msg?: unknown };
        return `${Array.isArray(error.loc) ? error.loc.join('.') + ': ' : ''}${String(error.msg || 'Solicitud inválida')}`;
      }).join('; ') };
    }
    if (typeof detail === 'object' && detail !== null) {
      const error = detail as { message?: unknown; code?: unknown };
      return { message: typeof error.message === 'string' ? error.message : `Error HTTP ${status}`, code: typeof error.code === 'string' ? error.code : undefined };
    }
  }
  return { message: typeof body === 'string' && body ? body : `Error HTTP ${status}` };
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
      const error = serverError(body, response.status);
      throw new ApiError(error.message, response.status, error.code);
    }
    return body as T;
  },
  get<T>(path: string) { return this.request<T>(path); },
  post<T>(path: string, body: unknown) { return this.request<T>(path, { method: 'POST', body: JSON.stringify(body) }); },
  put<T>(path: string, body: unknown) { return this.request<T>(path, { method: 'PUT', body: JSON.stringify(body) }); },
  delete<T>(path: string) { return this.request<T>(path, { method: 'DELETE' }); },
};
