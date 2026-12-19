export interface TravelAlternative {
  kind: 'later_time' | 'alternate_machine' | 'alternate_resources' | 'alternate_operator' | string;
  start: string;
  end: string;
  machine_ids?: string[] | null;
  operator_id?: string | null;
  label?: string | null;
  machine_codes?: string[] | null;
  operator_name?: string | null;
}

export interface TravelInfeasibleDetails {
  resource?: { id: string; type: string; label: string };
  direction?: 'from_previous' | 'to_next' | string;
  previous_job?: { booking_id: string; job_id: string; start: string; end: string } | null;
  previous_village?: { id: string; name: string; is_depot: boolean } | null;
  next_job?: { booking_id: string; job_id: string; start: string; end: string } | null;
  next_village?: { id: string; name: string; is_depot: boolean } | null;
  needed_minutes?: number;
  available_minutes?: number;
  earliest_feasible_start?: string | null;
  alternatives?: TravelAlternative[];
}

export interface ResourceConflictDetails {
  resource_id?: string;
  resource_label?: string;
  conflicting_booking_id?: string;
  start?: string;
  end?: string;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
  detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
}

export type ApiErrorCode =
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'RESOURCE_CONFLICT'
  | 'TRAVEL_INFEASIBLE'
  | 'INVALID_STATE_TRANSITION'
  | 'VALIDATION_ERROR'
  | 'NETWORK_ERROR'
  | 'SERVER_ERROR'
  | string;

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly details: unknown;

  constructor(status: number, code: ApiErrorCode, message: string, details: unknown = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }

  isTravelInfeasible(): this is ApiError & { details: TravelInfeasibleDetails } {
    return this.code === 'TRAVEL_INFEASIBLE' && this.details !== null && typeof this.details === 'object';
  }

  isResourceConflict(): this is ApiError & { details: ResourceConflictDetails } {
    return this.code === 'RESOURCE_CONFLICT';
  }

  getTravelDetails(): TravelInfeasibleDetails | null {
    if (!this.isTravelInfeasible()) return null;
    return this.details as TravelInfeasibleDetails;
  }
}

export function mapStatusToCode(status: number): ApiErrorCode {
  if (status === 401) return 'UNAUTHORIZED';
  if (status === 403) return 'FORBIDDEN';
  if (status === 404) return 'NOT_FOUND';
  if (status === 409) return 'RESOURCE_CONFLICT';
  if (status === 422) return 'VALIDATION_ERROR';
  if (status >= 500) return 'SERVER_ERROR';
  return 'API_ERROR';
}

export function parseApiError(status: number, payload: unknown, fallbackText?: string): ApiError {
  if (payload && typeof payload === 'object') {
    const env = payload as ApiErrorEnvelope;
    if (env.error && typeof env.error === 'object') {
      const code = env.error.code || mapStatusToCode(status);
      const message = env.error.message || fallbackText || `Request failed (${status})`;
      return new ApiError(status, code, message, env.error.details ?? null);
    }
    if (typeof env.detail === 'string') {
      return new ApiError(status, mapStatusToCode(status), env.detail, null);
    }
    if (Array.isArray(env.detail) && env.detail.length > 0) {
      const first = env.detail[0];
      const message = first?.msg ?? `Validation failed (${status})`;
      return new ApiError(status, 'VALIDATION_ERROR', message, env.detail);
    }
  }
  return new ApiError(status, mapStatusToCode(status), fallbackText || `Request failed (${status})`, null);
}
