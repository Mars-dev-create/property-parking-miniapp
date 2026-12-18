import { request } from "@/api/request";

export type AuditResult = "succeeded";

export type AuditLogListItem = {
  audit_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  actor_user_id: string;
  actor_display_name: string;
  reason: string | null;
  request_id: string;
  result: AuditResult;
  created_at: string;
};

export type AuditLogListData = {
  items: AuditLogListItem[];
  next_cursor: string | null;
  has_more: boolean;
};

export type AuditLogDetail = AuditLogListItem & {
  before_summary: Record<string, unknown>;
  after_summary: Record<string, unknown>;
};

export type AuditLogFilters = {
  action?: string;
  actor_user_id?: string;
  resource_type?: string;
  from_time?: string;
  to_time?: string;
  cursor?: string;
  page_size?: number;
};

function auditQuery(filters: AuditLogFilters): string {
  const query = Object.entries(filters)
    .filter(([, value]) => value !== undefined && value !== "")
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join("&");
  return query ? `?${query}` : "";
}

export async function listAuditLogs(
  filters: AuditLogFilters = {},
): Promise<AuditLogListData> {
  const response = await request<AuditLogListData>({
    path: `/audit-logs${auditQuery(filters)}`,
  });
  return response.data;
}

export async function getAuditLog(auditId: string): Promise<AuditLogDetail> {
  const response = await request<AuditLogDetail>({
    path: `/audit-logs/${encodeURIComponent(auditId)}`,
  });
  return response.data;
}
