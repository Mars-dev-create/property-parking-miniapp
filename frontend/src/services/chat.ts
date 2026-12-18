import { appConfig } from "@/config/env";
import { request } from "@/api/request";
import { upload } from "@/api/upload";

export type ChatTransportKind = string;

export type ChatStatusData = {
  enabled: boolean;
  transport: ChatTransportKind;
  max_text_length: number;
  max_image_bytes: number;
};

export type ChatMessageType = "text" | "image";

export type ChatModerationStatus = "approved" | "pending" | "rejected";

export type ChatLastMessageData = {
  message_id: string;
  sender_name: string;
  message_type: ChatMessageType;
  preview: string;
  created_at: string;
};

export type ChatConversationData = {
  group_id: string;
  unread_count: number;
  can_send: boolean;
  last_message: ChatLastMessageData | null;
};

export type ChatConversationsData = {
  items: ChatConversationData[];
};

export type ChatGroupData = {
  group_id: string;
  group_name: string;
  member_count: number;
  can_read: boolean;
  can_send: boolean;
  read_only: boolean;
  unread_count: number;
  /** 我在本群的昵称，群内可见；为空表示用全局昵称。 */
  my_nickname?: string | null;
  /** 我给这个群起的备注，只有自己可见。 */
  my_remark?: string | null;
};

export type UpdateMyMembershipInput = {
  /** 不传表示不改；显式传 null 表示清空。 */
  nickname?: string | null;
  remark?: string | null;
};

export type ChatMessageData = {
  message_id: string;
  group_id: string;
  client_message_id: string;
  sender_user_id: string;
  sender_name: string;
  message_type: ChatMessageType;
  text: string | null;
  image_url: string | null;
  moderation_status: ChatModerationStatus;
  created_at: string;
};

export type ChatMessagePageData = {
  items: ChatMessageData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type ChatMessageFilters = {
  cursor?: string;
  page_size?: number;
};

export type SendChatMessageInput =
  | {
      client_message_id: string;
      message_type: "text";
      text: string;
    }
  | {
      client_message_id: string;
      message_type: "image";
      image_file_id: string;
    };

export type ChatImageUploadData = {
  file_id: string;
  content_type: "image/jpeg" | "image/png";
  size_bytes: number;
  moderation_status: ChatModerationStatus;
  trace_id: string;
};

export type ChatReadResultData = {
  group_id: string;
  last_read_message_id: string;
  read_at: string;
  unread_count: number;
};

export type ChatReportResultData = {
  report_id: string;
  status: "pending" | "handled" | "dismissed";
};

export type ChatReportStatus = "pending" | "handled" | "dismissed";

export type ChatReportAction = "hide" | "dismiss";

export type ChatReportMessagePreviewData = {
  type: ChatMessageType;
  preview: string;
};

export type ChatReportData = {
  report_id: string;
  message_id: string;
  reporter_user_id: string;
  reporter_name: string;
  reason: string;
  status: ChatReportStatus;
  created_at: string;
  message: ChatReportMessagePreviewData;
};

export type ChatReportPageData = {
  items: ChatReportData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type ChatReportFilters = {
  status?: ChatReportStatus;
  cursor?: string;
  page_size?: number;
};

export type ChatReportActionData = {
  report_id: string;
  status: ChatReportStatus;
};

export type ChatWsTicketData = {
  ticket: string;
  expires_at: string;
  ws_path: string;
};

export function chatMessageQuery(filters: ChatMessageFilters = {}): string {
  return [
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 20}`,
  ]
    .filter(Boolean)
    .join("&");
}

export function chatReportQuery(filters: ChatReportFilters = {}): string {
  return [
    `status=${filters.status ?? "pending"}`,
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 20}`,
  ]
    .filter(Boolean)
    .join("&");
}

export async function getChatStatus(): Promise<ChatStatusData> {
  const response = await request<ChatStatusData>({ path: "/chat/status" });
  return response.data;
}

export async function listChatConversations(): Promise<ChatConversationsData> {
  const response = await request<ChatConversationsData>({
    path: "/chat/conversations",
  });
  return response.data;
}

export async function getGroupChat(groupId: string): Promise<ChatGroupData> {
  const response = await request<ChatGroupData>({
    path: `/groups/${encodeURIComponent(groupId)}/chat`,
  });
  return response.data;
}

/** 改我在本群的昵称与群备注；两个字段可以单独提交。 */
export async function updateMyGroupMembership(
  groupId: string,
  input: UpdateMyMembershipInput,
): Promise<ChatGroupData> {
  const response = await request<ChatGroupData>({
    path: `/groups/${encodeURIComponent(groupId)}/members/me`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function listChatMessages(
  groupId: string,
  filters: ChatMessageFilters = {},
): Promise<ChatMessagePageData> {
  const response = await request<ChatMessagePageData>({
    path: `/groups/${encodeURIComponent(groupId)}/messages?${chatMessageQuery(filters)}`,
  });
  return response.data;
}

export async function sendChatMessage(
  groupId: string,
  input: SendChatMessageInput,
  idempotencyKey: string = input.client_message_id,
): Promise<ChatMessageData> {
  const response = await request<ChatMessageData>({
    path: `/groups/${encodeURIComponent(groupId)}/messages`,
    method: "POST",
    data: input,
    idempotencyKey,
  });
  return response.data;
}

export async function uploadChatImage(
  groupId: string,
  filePath: string,
): Promise<ChatImageUploadData> {
  const response = await upload<ChatImageUploadData>({
    path: `/groups/${encodeURIComponent(groupId)}/images`,
    filePath,
  });
  return response.data;
}

export async function markChatRead(
  groupId: string,
  lastMessageId: string,
): Promise<ChatReadResultData> {
  const response = await request<ChatReadResultData>({
    path: `/groups/${encodeURIComponent(groupId)}/read`,
    method: "POST",
    data: { last_message_id: lastMessageId },
  });
  return response.data;
}

export async function reportChatMessage(
  groupId: string,
  messageId: string,
  reason: string,
): Promise<ChatReportResultData> {
  const response = await request<ChatReportResultData>({
    path: `/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(messageId)}/report`,
    method: "POST",
    data: { reason },
  });
  return response.data;
}

export async function listChatReports(
  groupId: string,
  filters: ChatReportFilters = {},
): Promise<ChatReportPageData> {
  const response = await request<ChatReportPageData>({
    path: `/groups/${encodeURIComponent(groupId)}/reports?${chatReportQuery(filters)}`,
  });
  return response.data;
}

export async function resolveChatReport(
  groupId: string,
  reportId: string,
  action: ChatReportAction,
  reason?: string,
): Promise<ChatReportActionData> {
  const response = await request<ChatReportActionData>({
    path: `/groups/${encodeURIComponent(groupId)}/reports/${encodeURIComponent(reportId)}/actions/resolve`,
    method: "POST",
    data: reason ? { action, reason } : { action },
  });
  return response.data;
}

export async function createChatWsTicket(): Promise<ChatWsTicketData> {
  const response = await request<ChatWsTicketData>({
    path: "/chat/ws-ticket",
    method: "POST",
  });
  return response.data;
}

function apiOrigin(): string {
  const match = /^(https?):\/\/([^/]+)/i.exec(appConfig.apiBaseUrl);
  if (!match) return "";
  const scheme = match[1]?.toLowerCase() ?? "";
  const host = match[2] ?? "";
  return scheme && host ? `${scheme}://${host}` : "";
}

/**
 * Signed chat image URLs are short-lived and do not need an Authorization
 * header. Absolute URLs are returned as-is; relative ones are anchored to the
 * configured API origin so no base URL is hardcoded here.
 */
export function resolveChatImageUrl(imageUrl: string | null): string {
  if (!imageUrl) return "";
  if (/^https?:\/\//i.test(imageUrl)) return imageUrl;
  const origin = apiOrigin();
  if (!origin) return imageUrl;
  return `${origin}${imageUrl.startsWith("/") ? imageUrl : `/${imageUrl}`}`;
}

/**
 * Builds the WebSocket URL from the ticket path and the configured API base.
 * No hardcoded host: http(s) origin is swapped for ws(s), then the server
 * supplied ws_path is appended.
 */
export function buildChatSocketUrl(ticket: ChatWsTicketData): string {
  const match = /^(https?):\/\/([^/]+)/i.exec(appConfig.apiBaseUrl);
  if (!match) return "";
  const scheme = match[1]?.toLowerCase() === "https" ? "wss" : "ws";
  const host = match[2] ?? "";
  if (!host) return "";
  const path = ticket.ws_path.startsWith("/")
    ? ticket.ws_path
    : `/${ticket.ws_path}`;
  return `${scheme}://${host}${path}?ticket=${encodeURIComponent(ticket.ticket)}`;
}
