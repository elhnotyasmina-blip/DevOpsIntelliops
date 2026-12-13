export interface AuditActor {
  type: string;
  id: string | null;
  name: string | null;
}

export interface AuditSubject {
  type: string;
  id: string | null;
}

export interface AuditLog {
  id: number;
  occurred_at: string;
  actor: AuditActor;
  action: string;
  subject: AuditSubject | null;
  details: Record<string, unknown>;
  ip: string | null;
}

export interface AuditFilters {
  from?: string;
  to?: string;
  action?: string;
  actor_type?: string;
  actor_id?: string;
  subject_type?: string;
  subject_id?: string;
  trace_id?: string;
}

export interface AuditListParams extends AuditFilters {
  per_page?: number;
  cursor?: string;
}

export interface AuditPagination {
  per_page: number;
  next_cursor: string | null;
  prev_cursor: string | null;
}

export interface AuditListResponse {
  data: AuditLog[];
  meta: AuditPagination;
}

export interface AuditDetailResponse {
  data: AuditLog;
}

export interface AuditIntegrityProblem {
  id: number;
  problem: string;
}

export interface AuditIntegrityResponse {
  status: 'INTACT' | 'ALTERED';
  checked_rows: number;
  checked_at: string;
  problems: AuditIntegrityProblem[];
}
