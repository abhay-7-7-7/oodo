import { ApiError, parseApiError } from './errors';

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
).replace(/\/+$/, '');

type TokenGetter = () => string | null;
type UnauthorizedHandler = () => void;
type MutationHook = (req: { method: string; path: string; body?: unknown }) => Promise<void> | void;

let getToken: TokenGetter = () => null;
let onUnauthorized: UnauthorizedHandler = () => undefined;
let beforeMutationHook: MutationHook | null = null;

export function configureApiClient(opts: {
  getToken: TokenGetter;
  onUnauthorized: UnauthorizedHandler;
  /** Seam for future offline queue / retry interceptor (no-op in current phase). */
  beforeMutation?: MutationHook;
}): void {
  getToken = opts.getToken;
  onUnauthorized = opts.onUnauthorized;
  beforeMutationHook = opts.beforeMutation ?? null;
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  query?: Record<string, string | number | boolean | null | undefined>;
  body?: unknown;
  formData?: FormData;
  headers?: Record<string, string>;
  skipAuth?: boolean;
  skipUnauthorizedHandler?: boolean;
  responseType?: 'json' | 'blob' | 'text';
  signal?: AbortSignal;
}

function buildUrl(
  path: string,
  query?: Record<string, string | number | boolean | null | undefined>,
): string {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  const url = new URL(`${API_BASE_URL}${normalized}`, window.location.origin);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') {
        url.searchParams.set(k, String(v));
      }
    }
  }
  return url.toString();
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET';
  const url = buildUrl(path, options.query);
  const headers: Record<string, string> = {
    Accept: options.responseType === 'blob' ? '*/*' : 'application/json',
    ...options.headers,
  };

  if (!options.skipAuth) {
    const token = getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
  }

  let body: BodyInit | undefined;
  if (options.formData) {
    body = options.formData;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }

  // Seam hook for future offline queue / optimistic mutation logging.
  if (method !== 'GET' && beforeMutationHook) {
    await beforeMutationHook({ method, path, body: options.body });
  }

  let res: Response;
  try {
    res = await fetch(url, { method, headers, body, signal: options.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiError(0, 'NETWORK_ERROR', 'Network error. Please check your connection.');
  }

  if (res.status === 401 && !options.skipUnauthorizedHandler) {
    onUnauthorized();
  }

  if (!res.ok) {
    const ct = res.headers.get('content-type') ?? '';
    let payload: unknown = null;
    let text = '';
    if (ct.includes('application/json')) {
      payload = await res.json().catch(() => null);
    } else {
      text = await res.text().catch(() => '');
    }
    throw parseApiError(res.status, payload, text || res.statusText);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  if (options.responseType === 'blob') {
    return (await res.blob()) as T;
  }

  if (options.responseType === 'text') {
    return (await res.text()) as T;
  }

  const contentType = res.headers.get('content-type') ?? '';
  if (!contentType.includes('application/json')) {
    return (await res.text()) as T;
  }

  return (await res.json()) as T;
}

/**
 * Single mutation helper that all state-changing calls can route through.
 * Provides a clean seam for future offline queue, retry, or telemetry.
 */
export async function mutate<T>(
  path: string,
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  body?: unknown,
  options?: Omit<RequestOptions, 'method' | 'body'>,
): Promise<T> {
  return request<T>(path, { ...options, method, body });
}

export interface Paginated<T> {
  items: T[];
  total: number;
}
