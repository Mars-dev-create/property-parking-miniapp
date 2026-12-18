import { computed, ref } from "vue";
import { defineStore } from "pinia";

import { createIdempotencyKey } from "@/api/ids";
import { ApiClientError } from "@/api/response";
import {
  buildChatSocketUrl,
  createChatWsTicket,
  getChatStatus,
  getGroupChat,
  listChatConversations,
  listChatMessages,
  listChatReports,
  markChatRead,
  reportChatMessage,
  resolveChatReport,
  sendChatMessage,
  uploadChatImage,
  type ChatConversationData,
  type ChatGroupData,
  type ChatImageUploadData,
  type ChatMessageData,
  type ChatMessageType,
  type ChatModerationStatus,
  type ChatReportAction,
  type ChatReportData,
  type ChatStatusData,
} from "@/services/chat";
import { useSessionStore } from "@/stores/session";

export type ChatRoomStatus =
  | "idle"
  | "loading"
  | "ready"
  | "empty"
  | "error"
  | "no-permission";

export type ChatRealtimeState =
  | "idle"
  | "connecting"
  | "online"
  | "offline"
  | "disabled";

export type ChatLocalState = "sent" | "sending" | "failed";

export type ChatReportsStatus =
  | "idle"
  | "loading"
  | "ready"
  | "empty"
  | "error"
  | "no-permission";

export type ChatMessageView = ChatMessageData & {
  local_state: ChatLocalState;
  local_image_path: string | null;
};

export type ChatPendingSend = {
  client_message_id: string;
  group_id: string;
  message_type: ChatMessageType;
  text: string | null;
  file_path: string | null;
  size_bytes: number;
  image_file_id: string | null;
  status: "sending" | "failed";
};

type ChatServerFrame =
  | { type: "ready" }
  | { type: "pong" }
  | { type: "message.created"; data: ChatMessageData }
  | { type: "message.updated"; data: ChatMessageData }
  | {
      type: "read.updated";
      data: {
        group_id: string;
        last_read_message_id: string;
        unread_count: number;
      };
    };

const MESSAGE_PAGE_SIZE = 20;
const MAX_RETAINED_MESSAGES = 200;
const MAX_RECONNECT_ATTEMPTS = 6;
const POLL_INTERVAL_MS = 15_000;
const DEFAULT_MAX_IMAGE_BYTES = 5 * 1024 * 1024;

function readableError(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function roomFailureStatus(error: unknown): ChatRoomStatus {
  if (
    error instanceof ApiClientError &&
    (error.statusCode === 403 || error.statusCode === 404)
  ) {
    return "no-permission";
  }
  return "error";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isMessageType(value: unknown): value is ChatMessageType {
  return value === "text" || value === "image";
}

function isModerationStatus(value: unknown): value is ChatModerationStatus {
  return value === "approved" || value === "pending" || value === "rejected";
}

function isChatMessageData(value: unknown): value is ChatMessageData {
  if (!isRecord(value)) return false;
  return (
    typeof value.message_id === "string" &&
    typeof value.group_id === "string" &&
    typeof value.client_message_id === "string" &&
    typeof value.sender_user_id === "string" &&
    typeof value.sender_name === "string" &&
    isMessageType(value.message_type) &&
    (typeof value.text === "string" || value.text === null) &&
    (typeof value.image_url === "string" || value.image_url === null) &&
    isModerationStatus(value.moderation_status) &&
    typeof value.created_at === "string"
  );
}

function parseServerFrame(raw: unknown): ChatServerFrame | null {
  if (typeof raw !== "string") return null;
  let payload: unknown;
  try {
    payload = JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
  if (!isRecord(payload) || typeof payload.type !== "string") return null;
  if (payload.type === "pong") return { type: "pong" };
  if (payload.type === "ready") return { type: "ready" };
  if (payload.type === "message.created" && isChatMessageData(payload.data)) {
    return { type: "message.created", data: payload.data };
  }
  if (payload.type === "message.updated" && isChatMessageData(payload.data)) {
    return { type: "message.updated", data: payload.data };
  }
  if (
    payload.type === "read.updated" &&
    isRecord(payload.data) &&
    typeof payload.data.group_id === "string" &&
    typeof payload.data.last_read_message_id === "string" &&
    typeof payload.data.unread_count === "number"
  ) {
    return {
      type: "read.updated",
      data: {
        group_id: payload.data.group_id,
        last_read_message_id: payload.data.last_read_message_id,
        unread_count: payload.data.unread_count,
      },
    };
  }
  return null;
}

function messagePreview(message: {
  message_type: ChatMessageType;
  text: string | null;
}): string {
  if (message.message_type === "image") return "[图片]";
  return message.text?.trim() || "[消息]";
}

function messageKey(message: {
  message_id: string;
  client_message_id: string;
}): string {
  return message.client_message_id
    ? `client:${message.client_message_id}`
    : `server:${message.message_id}`;
}

function compareMessages(a: ChatMessageView, b: ChatMessageView): number {
  const at = Date.parse(a.created_at);
  const bt = Date.parse(b.created_at);
  if (!Number.isNaN(at) && !Number.isNaN(bt) && at !== bt) return at - bt;
  return a.message_id.localeCompare(b.message_id);
}

function isLocalMessageId(messageId: string): boolean {
  return messageId.startsWith("local:");
}

export const useChatStore = defineStore("chat", () => {
  const sessionStore = useSessionStore();

  const chatStatus = ref<ChatStatusData | null>(null);
  const conversations = ref<Record<string, ChatConversationData>>({});
  const conversationsError = ref("");
  const roomStatus = ref<Record<string, ChatRoomStatus>>({});
  const roomErrors = ref<Record<string, string>>({});
  const roomMeta = ref<Record<string, ChatGroupData>>({});
  const messages = ref<Record<string, ChatMessageView[]>>({});
  const pendingSends = ref<Record<string, ChatPendingSend>>({});
  const nextCursor = ref<Record<string, string | null>>({});
  const hasMore = ref<Record<string, boolean>>({});
  const loadingOlder = ref<Record<string, boolean>>({});
  const actionError = ref("");
  const readError = ref("");
  const realtimeState = ref<ChatRealtimeState>("idle");
  const realtimeMessage = ref("");
  const activeGroupId = ref<string | null>(null);
  const reportsStatus = ref<Record<string, ChatReportsStatus>>({});
  const reportItems = ref<Record<string, ChatReportData[]>>({});
  const reportErrors = ref<Record<string, string>>({});
  const reportHasMore = ref<Record<string, boolean>>({});
  const reportActionError = ref("");
  const reportActionsInFlight = ref<Record<string, boolean>>({});

  const loadingRooms = new Set<string>();
  const readInFlight = new Set<string>();
  const lastMarkedRead = new Map<string, string>();
  const queuedReadTarget = new Map<string, string>();
  let socketTask: UniNamespace.SocketTask | null = null;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  let reconnectAttempt = 0;

  const unreadByGroup = computed<Record<string, number>>(() => {
    const result: Record<string, number> = {};
    for (const [groupId, conversation] of Object.entries(conversations.value)) {
      result[groupId] = conversation.unread_count;
    }
    for (const [groupId, meta] of Object.entries(roomMeta.value)) {
      if (result[groupId] === undefined) {
        result[groupId] = meta.unread_count;
      }
    }
    return result;
  });

  const totalUnread = computed(() =>
    Object.values(unreadByGroup.value).reduce((sum, value) => sum + value, 0),
  );

  const maxTextLength = computed(() => chatStatus.value?.max_text_length ?? 2000);
  const maxImageBytes = computed(() => {
    const configured = chatStatus.value?.max_image_bytes ?? 0;
    return configured > 0 ? configured : DEFAULT_MAX_IMAGE_BYTES;
  });

  function conversationFor(groupId: string): ChatConversationData | null {
    return conversations.value[groupId] ?? null;
  }

  function statusFor(groupId: string): ChatRoomStatus {
    return roomStatus.value[groupId] ?? "idle";
  }

  function errorFor(groupId: string): string {
    return roomErrors.value[groupId] ?? "";
  }

  function metaFor(groupId: string): ChatGroupData | null {
    return roomMeta.value[groupId] ?? null;
  }

  function messagesFor(groupId: string): ChatMessageView[] {
    return messages.value[groupId] ?? [];
  }

  function hasMoreFor(groupId: string): boolean {
    return hasMore.value[groupId] === true;
  }

  function isLoadingOlderFor(groupId: string): boolean {
    return loadingOlder.value[groupId] === true;
  }

  function pendingFor(clientMessageId: string): ChatPendingSend | null {
    return pendingSends.value[clientMessageId] ?? null;
  }

  function reportsStatusFor(groupId: string): ChatReportsStatus {
    return reportsStatus.value[groupId] ?? "idle";
  }

  function reportsFor(groupId: string): ChatReportData[] {
    return reportItems.value[groupId] ?? [];
  }

  function reportsErrorFor(groupId: string): string {
    return reportErrors.value[groupId] ?? "";
  }

  function reportsHasMoreFor(groupId: string): boolean {
    return reportHasMore.value[groupId] === true;
  }

  function isReportActionPending(reportId: string): boolean {
    return reportActionsInFlight.value[reportId] === true;
  }

  function setRoomStatus(groupId: string, status: ChatRoomStatus): void {
    roomStatus.value = { ...roomStatus.value, [groupId]: status };
  }

  function setRoomError(groupId: string, message: string): void {
    roomErrors.value = { ...roomErrors.value, [groupId]: message };
  }

  function setPending(pending: ChatPendingSend): void {
    pendingSends.value = {
      ...pendingSends.value,
      [pending.client_message_id]: pending,
    };
  }

  function dropPending(clientMessageId: string): void {
    const next = { ...pendingSends.value };
    delete next[clientMessageId];
    pendingSends.value = next;
  }

  function updateMessageState(
    groupId: string,
    clientMessageId: string,
    state: ChatLocalState,
  ): void {
    const current = messages.value[groupId];
    if (!current) return;
    messages.value = {
      ...messages.value,
      [groupId]: current.map((message) =>
        message.client_message_id === clientMessageId
          ? { ...message, local_state: state }
          : message,
      ),
    };
  }

  function markPendingImageRejected(
    groupId: string,
    clientMessageId: string,
  ): void {
    const current = messages.value[groupId];
    if (!current) return;
    messages.value = {
      ...messages.value,
      [groupId]: current.map((message) =>
        message.client_message_id === clientMessageId
          ? {
              ...message,
              moderation_status: "rejected" as ChatModerationStatus,
              image_url: null,
              local_state: "sent" as ChatLocalState,
            }
          : message,
      ),
    };
  }

  function upsertMessages(groupId: string, incoming: ChatMessageData[]): void {
    if (!incoming.length) return;
    const current = messages.value[groupId] ?? [];
    const byKey = new Map<string, ChatMessageView>();
    for (const message of current) {
      byKey.set(messageKey(message), message);
    }
    for (const message of incoming) {
      const key = messageKey(message);
      const existing = byKey.get(key);
      byKey.set(key, {
        ...message,
        local_state: "sent",
        local_image_path:
          message.message_type === "image" && message.image_url
            ? null
            : (existing?.local_image_path ?? null),
      });
    }
    const ordered = [...byKey.values()].sort(compareMessages);
    messages.value = {
      ...messages.value,
      [groupId]: ordered.slice(-MAX_RETAINED_MESSAGES),
    };
  }

  function optimisticMessage(pending: ChatPendingSend): ChatMessageView {
    return {
      message_id: `local:${pending.client_message_id}`,
      group_id: pending.group_id,
      client_message_id: pending.client_message_id,
      sender_user_id: sessionStore.userId ?? "self",
      sender_name: "我",
      message_type: pending.message_type,
      text: pending.text,
      image_url: null,
      moderation_status: "approved",
      created_at: new Date().toISOString(),
      local_state: pending.status,
      local_image_path: pending.file_path,
    };
  }

  function upsertOptimistic(pending: ChatPendingSend): void {
    const current = messages.value[pending.group_id] ?? [];
    const key = `client:${pending.client_message_id}`;
    const existingIndex = current.findIndex(
      (message) => messageKey(message) === key,
    );
    const optimistic = optimisticMessage(pending);
    const next =
      existingIndex >= 0
        ? current.map((message, index) =>
            index === existingIndex
              ? { ...optimistic, local_image_path: message.local_image_path }
              : message,
          )
        : [...current, optimistic];
    messages.value = {
      ...messages.value,
      [pending.group_id]: next.slice(-MAX_RETAINED_MESSAGES),
    };
    if (roomStatus.value[pending.group_id] === "empty") {
      setRoomStatus(pending.group_id, "ready");
    }
  }

  function applyUnread(groupId: string, unreadCount: number): void {
    const safeCount = Math.max(0, unreadCount);
    const conversation = conversations.value[groupId];
    if (conversation) {
      conversations.value = {
        ...conversations.value,
        [groupId]: { ...conversation, unread_count: safeCount },
      };
    }
    const meta = roomMeta.value[groupId];
    if (meta) {
      roomMeta.value = {
        ...roomMeta.value,
        [groupId]: { ...meta, unread_count: safeCount },
      };
    }
  }

  function applyIncomingMessage(message: ChatMessageData): void {
    const groupId = message.group_id;
    upsertMessages(groupId, [message]);
    if (roomStatus.value[groupId] === "empty") {
      setRoomStatus(groupId, "ready");
    }
    const isMine = Boolean(
      sessionStore.userId && message.sender_user_id === sessionStore.userId,
    );
    const isActiveGroup = activeGroupId.value === groupId;
    const existing = conversations.value[groupId];
    const nextUnread =
      isActiveGroup || isMine
        ? 0
        : Math.max(0, (existing?.unread_count ?? 0) + 1);
    conversations.value = {
      ...conversations.value,
      [groupId]: {
        group_id: groupId,
        unread_count: nextUnread,
        can_send:
          existing?.can_send ?? roomMeta.value[groupId]?.can_send ?? true,
        last_message: {
          message_id: message.message_id,
          sender_name: message.sender_name,
          message_type: message.message_type,
          preview: messagePreview(message),
          created_at: message.created_at,
        },
      },
    };
    if (isActiveGroup) {
      applyUnread(groupId, 0);
      void markRead(groupId, message.message_id);
    }
  }

  function applyMessageUpdate(message: ChatMessageData): void {
    const groupId = message.group_id;
    const current = messages.value[groupId];
    if (!current?.length) {
      if (message.moderation_status === "approved") {
        applyIncomingMessage(message);
      }
      return;
    }
    let matched = false;
    const next = current.map((existing) => {
      const sameMessage =
        existing.message_id === message.message_id ||
        (message.client_message_id !== "" &&
          existing.client_message_id === message.client_message_id);
      if (!sameMessage) return existing;
      matched = true;
      return {
        ...message,
        local_state: "sent" as ChatLocalState,
        local_image_path:
          message.moderation_status === "approved" && message.image_url
            ? null
            : existing.local_image_path,
      };
    });
    if (!matched) {
      // A pending image is only visible to its sender, so other members first
      // learn about it when the approved update arrives.
      if (message.moderation_status === "approved") {
        applyIncomingMessage(message);
      }
      return;
    }
    messages.value = { ...messages.value, [groupId]: next };
  }

  async function loadChatStatus(): Promise<void> {
    try {
      chatStatus.value = await getChatStatus();
    } catch {
      // Status is an enhancement; history and sending still work without it.
      chatStatus.value = chatStatus.value ?? null;
    }
  }

  async function loadConversations(): Promise<boolean> {
    conversationsError.value = "";
    try {
      const result = await listChatConversations();
      const next: Record<string, ChatConversationData> = {};
      for (const item of result.items) {
        next[item.group_id] = item;
      }
      conversations.value = next;
      return true;
    } catch (error) {
      // Keep the previous snapshot so a transient failure never hides badges.
      conversationsError.value = readableError(
        error,
        "群聊未读状态加载失败，请稍后重试",
      );
      return false;
    }
  }

  async function markRead(
    groupId: string,
    messageId?: string,
  ): Promise<boolean> {
    const list = messages.value[groupId] ?? [];
    const targetId =
      messageId ??
      [...list]
        .reverse()
        .find((message) => !isLocalMessageId(message.message_id))?.message_id;
    if (!targetId || isLocalMessageId(targetId)) return false;

    applyUnread(groupId, 0);
    if (lastMarkedRead.get(groupId) === targetId) return true;
    if (readInFlight.has(groupId)) {
      queuedReadTarget.set(groupId, targetId);
      return true;
    }

    readInFlight.add(groupId);
    readError.value = "";
    try {
      const result = await markChatRead(groupId, targetId);
      lastMarkedRead.set(groupId, result.last_read_message_id || targetId);
      applyUnread(groupId, result.unread_count);
      return true;
    } catch (error) {
      readError.value = readableError(error, "已读状态同步失败，请稍后重试");
      return false;
    } finally {
      readInFlight.delete(groupId);
      const queued = queuedReadTarget.get(groupId);
      queuedReadTarget.delete(groupId);
      if (queued && queued !== lastMarkedRead.get(groupId)) {
        void markRead(groupId, queued);
      }
    }
  }

  async function loadRoom(groupId: string): Promise<void> {
    if (!groupId || loadingRooms.has(groupId)) return;
    loadingRooms.add(groupId);
    setRoomStatus(groupId, "loading");
    setRoomError(groupId, "");
    try {
      const [meta, page] = await Promise.all([
        getGroupChat(groupId),
        listChatMessages(groupId, { page_size: MESSAGE_PAGE_SIZE }),
      ]);
      roomMeta.value = { ...roomMeta.value, [groupId]: meta };
      if (!meta.can_read) {
        setRoomStatus(groupId, "no-permission");
        return;
      }
      upsertMessages(groupId, page.items);
      nextCursor.value = { ...nextCursor.value, [groupId]: page.next_cursor };
      hasMore.value = { ...hasMore.value, [groupId]: page.has_more };
      const list = messages.value[groupId] ?? [];
      setRoomStatus(groupId, list.length ? "ready" : "empty");
      if (meta.unread_count > 0) {
        void markRead(groupId);
      } else {
        applyUnread(groupId, 0);
      }
    } catch (error) {
      setRoomStatus(groupId, roomFailureStatus(error));
      setRoomError(
        groupId,
        readableError(error, "群聊加载失败，请稍后重试"),
      );
    } finally {
      loadingRooms.delete(groupId);
    }
    void ensureRealtime();
  }

  async function loadOlder(groupId: string): Promise<boolean> {
    const cursor = nextCursor.value[groupId] ?? null;
    if (
      loadingOlder.value[groupId] ||
      !hasMore.value[groupId] ||
      !cursor ||
      statusFor(groupId) === "loading"
    ) {
      return false;
    }
    loadingOlder.value = { ...loadingOlder.value, [groupId]: true };
    try {
      const page = await listChatMessages(groupId, {
        cursor,
        page_size: MESSAGE_PAGE_SIZE,
      });
      upsertMessages(groupId, page.items);
      nextCursor.value = { ...nextCursor.value, [groupId]: page.next_cursor };
      hasMore.value = { ...hasMore.value, [groupId]: page.has_more };
      return true;
    } catch (error) {
      actionError.value = readableError(
        error,
        "更早的消息加载失败，请稍后重试",
      );
      return false;
    } finally {
      loadingOlder.value = { ...loadingOlder.value, [groupId]: false };
    }
  }

  async function backfill(groupId: string): Promise<void> {
    const currentStatus = statusFor(groupId);
    if (
      currentStatus === "idle" ||
      currentStatus === "error" ||
      currentStatus === "no-permission"
    ) {
      await loadRoom(groupId);
      return;
    }
    if (currentStatus === "loading") return;
    try {
      const page = await listChatMessages(groupId, {
        page_size: MESSAGE_PAGE_SIZE,
      });
      await loadConversations();
      upsertMessages(groupId, page.items);
      if (!hasMore.value[groupId]) {
        nextCursor.value = { ...nextCursor.value, [groupId]: page.next_cursor };
        hasMore.value = { ...hasMore.value, [groupId]: page.has_more };
      }
      if (
        (messages.value[groupId]?.length ?? 0) > 0 &&
        roomStatus.value[groupId] === "empty"
      ) {
        setRoomStatus(groupId, "ready");
      }
      if (
        activeGroupId.value === groupId &&
        (conversations.value[groupId]?.unread_count ?? 0) > 0
      ) {
        await markRead(groupId);
      }
    } catch (error) {
      actionError.value = readableError(
        error,
        "消息刷新失败，请检查网络后重试",
      );
      startPollingFallback();
    }
  }

  async function openRoom(groupId: string): Promise<void> {
    if (!groupId) return;
    activeGroupId.value = groupId;
    if (!chatStatus.value) await loadChatStatus();
    const current = statusFor(groupId);
    if (
      current === "idle" ||
      current === "error" ||
      current === "no-permission"
    ) {
      await loadRoom(groupId);
    } else {
      await backfill(groupId);
    }
    void ensureRealtime();
  }

  function closeRoom(groupId: string): void {
    if (activeGroupId.value !== groupId) return;
    activeGroupId.value = null;
    stopPollingFallback();
    clearReconnectTimer();
    reconnectAttempt = 0;
    closeSocket();
    realtimeState.value = "idle";
    realtimeMessage.value = "";
  }

  async function deliverPending(pending: ChatPendingSend): Promise<boolean> {
    setPending({ ...pending, status: "sending" });
    updateMessageState(pending.group_id, pending.client_message_id, "sending");
    try {
      let imageFileId = pending.image_file_id;
      if (pending.message_type === "image" && !imageFileId) {
        if (!pending.file_path) {
          throw new Error("图片已失效，请重新选择图片");
        }
        const uploaded: ChatImageUploadData = await uploadChatImage(
          pending.group_id,
          pending.file_path,
        );
        imageFileId = uploaded.file_id;
        setPending({ ...pending, image_file_id: uploaded.file_id, status: "sending" });
      }
      const message = await sendChatMessage(
        pending.group_id,
        pending.message_type === "text"
          ? {
              client_message_id: pending.client_message_id,
              message_type: "text",
              text: pending.text ?? "",
            }
          : {
              client_message_id: pending.client_message_id,
              message_type: "image",
              image_file_id: imageFileId ?? "",
            },
        pending.client_message_id,
      );
      upsertMessages(pending.group_id, [message]);
      dropPending(pending.client_message_id);
      const existing = conversations.value[pending.group_id];
      conversations.value = {
        ...conversations.value,
        [pending.group_id]: {
          group_id: pending.group_id,
          unread_count:
            activeGroupId.value === pending.group_id
              ? 0
              : (existing?.unread_count ?? 0),
          can_send:
            existing?.can_send ?? roomMeta.value[pending.group_id]?.can_send ?? true,
          last_message: {
            message_id: message.message_id,
            sender_name: message.sender_name,
            message_type: message.message_type,
            preview: messagePreview(message),
            created_at: message.created_at,
          },
        },
      };
      actionError.value = "";
      return true;
    } catch (error) {
      if (
        pending.message_type === "image" &&
        error instanceof ApiClientError &&
        error.code === "CONTENT_REJECTED"
      ) {
        markPendingImageRejected(
          pending.group_id,
          pending.client_message_id,
        );
        dropPending(pending.client_message_id);
        actionError.value = "图片未通过审核，请更换图片后重试。";
        return false;
      }
      const latest = pendingSends.value[pending.client_message_id] ?? pending;
      setPending({ ...latest, status: "failed" });
      updateMessageState(pending.group_id, pending.client_message_id, "failed");
      actionError.value = readableError(
        error,
        "消息发送失败，请检查网络后重试",
      );
      return false;
    }
  }

  async function sendPending(
    groupId: string,
    input: {
      message_type: ChatMessageType;
      text: string | null;
      file_path: string | null;
      size_bytes: number;
      image_file_id: string | null;
    },
  ): Promise<boolean> {
    const meta = roomMeta.value[groupId];
    if (meta && !meta.can_send) {
      actionError.value = "当前群组已停用，只能查看历史消息。";
      return false;
    }
    const pending: ChatPendingSend = {
      client_message_id: createIdempotencyKey(),
      group_id: groupId,
      message_type: input.message_type,
      text: input.text,
      file_path: input.file_path,
      size_bytes: input.size_bytes,
      image_file_id: input.image_file_id,
      status: "sending",
    };
    setPending(pending);
    upsertOptimistic(pending);
    return deliverPending(pending);
  }

  async function sendText(groupId: string, rawText: string): Promise<boolean> {
    const text = rawText.trim();
    if (!text) {
      actionError.value = "请输入消息内容。";
      return false;
    }
    if (text.length > maxTextLength.value) {
      actionError.value = `消息不能超过 ${maxTextLength.value} 个字。`;
      return false;
    }
    return sendPending(groupId, {
      message_type: "text",
      text,
      file_path: null,
      size_bytes: 0,
      image_file_id: null,
    });
  }

  async function sendImage(
    groupId: string,
    filePath: string,
    sizeBytes: number,
  ): Promise<boolean> {
    if (!filePath) return false;
    if (
      sizeBytes > 0 &&
      maxImageBytes.value > 0 &&
      sizeBytes > maxImageBytes.value
    ) {
      actionError.value = `图片不能超过 ${Math.max(
        1,
        Math.floor(maxImageBytes.value / 1024 / 1024),
      )}MB，请压缩后重试。`;
      return false;
    }
    return sendPending(groupId, {
      message_type: "image",
      text: null,
      file_path: filePath,
      size_bytes: sizeBytes,
      image_file_id: null,
    });
  }

  async function retrySend(
    groupId: string,
    clientMessageId: string,
  ): Promise<boolean> {
    const pending = pendingSends.value[clientMessageId];
    if (!pending || pending.group_id !== groupId) return false;
    if (pending.status !== "failed") return false;
    return deliverPending(pending);
  }

  async function reportMessage(
    groupId: string,
    messageId: string,
    reason: string,
  ): Promise<boolean> {
    const trimmed = reason.trim();
    if (!trimmed) {
      actionError.value = "请填写举报原因。";
      return false;
    }
    if (trimmed.length > 200) {
      actionError.value = "举报原因不能超过 200 个字。";
      return false;
    }
    try {
      await reportChatMessage(groupId, messageId, trimmed);
      actionError.value = "";
      return true;
    } catch (error) {
      actionError.value = readableError(error, "举报提交失败，请稍后重试");
      return false;
    }
  }

  async function loadReports(groupId: string): Promise<void> {
    if (!groupId) return;
    reportsStatus.value = { ...reportsStatus.value, [groupId]: "loading" };
    reportErrors.value = { ...reportErrors.value, [groupId]: "" };
    try {
      const page = await listChatReports(groupId, {
        status: "pending",
        page_size: 20,
      });
      reportItems.value = { ...reportItems.value, [groupId]: page.items };
      reportHasMore.value = {
        ...reportHasMore.value,
        [groupId]: page.has_more,
      };
      reportsStatus.value = {
        ...reportsStatus.value,
        [groupId]: page.items.length ? "ready" : "empty",
      };
    } catch (error) {
      const status =
        error instanceof ApiClientError &&
        (error.statusCode === 403 || error.statusCode === 404)
          ? "no-permission"
          : "error";
      reportsStatus.value = { ...reportsStatus.value, [groupId]: status };
      reportErrors.value = {
        ...reportErrors.value,
        [groupId]: readableError(error, "举报列表加载失败，请稍后重试"),
      };
    }
  }

  async function resolveReport(
    groupId: string,
    reportId: string,
    action: ChatReportAction,
  ): Promise<boolean> {
    if (!groupId || !reportId || reportActionsInFlight.value[reportId]) {
      return false;
    }
    const report = (reportItems.value[groupId] ?? []).find(
      (item) => item.report_id === reportId,
    );
    if (!report) return false;
    reportActionsInFlight.value = {
      ...reportActionsInFlight.value,
      [reportId]: true,
    };
    reportActionError.value = "";
    try {
      await resolveChatReport(groupId, reportId, action);
      const remaining = (reportItems.value[groupId] ?? []).filter(
        (item) => item.report_id !== reportId,
      );
      reportItems.value = { ...reportItems.value, [groupId]: remaining };
      if (!remaining.length) {
        reportsStatus.value = { ...reportsStatus.value, [groupId]: "empty" };
      }
      return true;
    } catch (error) {
      reportActionError.value = readableError(
        error,
        "举报处理失败，请稍后重试",
      );
      return false;
    } finally {
      const next = { ...reportActionsInFlight.value };
      delete next[reportId];
      reportActionsInFlight.value = next;
    }
  }

  function handleSocketMessage(raw: unknown): void {
    const frame = parseServerFrame(raw);
    if (!frame) return;
    if (frame.type === "ready" || frame.type === "pong") {
      realtimeState.value = "online";
      return;
    }
    if (frame.type === "message.created") {
      applyIncomingMessage(frame.data);
      return;
    }
    if (frame.type === "message.updated") {
      applyMessageUpdate(frame.data);
      return;
    }
    const meta = roomMeta.value[frame.data.group_id];
    if (meta) {
      roomMeta.value = {
        ...roomMeta.value,
        [frame.data.group_id]: {
          ...meta,
          unread_count: frame.data.unread_count,
        },
      };
    }
    applyUnread(frame.data.group_id, frame.data.unread_count);
    lastMarkedRead.set(
      frame.data.group_id,
      frame.data.last_read_message_id,
    );
  }

  function handleSocketLoss(message: string): void {
    socketTask = null;
    if (!activeGroupId.value) {
      realtimeState.value = "idle";
      return;
    }
    realtimeState.value = "offline";
    realtimeMessage.value = message;
    startPollingFallback();
    scheduleReconnect();
  }

  function closeSocket(): void {
    if (!socketTask) return;
    const task = socketTask;
    socketTask = null;
    try {
      task.close({ code: 1000, reason: "client close" });
    } catch {
      // Closing an already closed socket is harmless.
    }
  }

  function hasSocketApi(): boolean {
    return (
      typeof uni !== "undefined" && typeof uni.connectSocket === "function"
    );
  }

  function clearReconnectTimer(): void {
    if (!reconnectTimer) return;
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  function scheduleReconnect(): void {
    if (reconnectTimer || reconnectAttempt >= MAX_RECONNECT_ATTEMPTS) return;
    reconnectAttempt += 1;
    const delay = Math.min(1000 * 2 ** (reconnectAttempt - 1), 15_000);
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      void ensureRealtime();
    }, delay);
  }

  function startPollingFallback(): void {
    if (pollTimer) return;
    pollTimer = setInterval(() => {
      const groupId = activeGroupId.value;
      if (!groupId) return;
      void backfill(groupId);
    }, POLL_INTERVAL_MS);
  }

  function stopPollingFallback(): void {
    if (!pollTimer) return;
    clearInterval(pollTimer);
    pollTimer = null;
  }

  async function ensureRealtime(): Promise<void> {
    if (!activeGroupId.value) return;
    if (
      realtimeState.value === "online" ||
      realtimeState.value === "connecting"
    ) {
      return;
    }
    if (!chatStatus.value) await loadChatStatus();
    if (chatStatus.value && !chatStatus.value.enabled) {
      realtimeState.value = "disabled";
      realtimeMessage.value = "实时连接不可用，消息将定时刷新。";
      startPollingFallback();
      return;
    }
    if (!hasSocketApi()) {
      realtimeState.value = "offline";
      realtimeMessage.value = "当前环境不支持实时连接，消息将定时刷新。";
      startPollingFallback();
      scheduleReconnect();
      return;
    }
    realtimeState.value = "connecting";
    realtimeMessage.value = "正在连接群聊服务…";
    try {
      const ticket = await createChatWsTicket();
      const url = buildChatSocketUrl(ticket);
      if (!url) throw new Error("缺少群聊服务地址");
      const task = uni.connectSocket({
        url,
        complete: () => undefined,
      });
      socketTask = task;
      task.onOpen(() => {
        realtimeState.value = "online";
        realtimeMessage.value = "";
        reconnectAttempt = 0;
        stopPollingFallback();
        const groupId = activeGroupId.value;
        if (groupId) void backfill(groupId);
      });
      task.onMessage((result) => {
        handleRealtimeFrame(result.data);
      });
      task.onClose(() => {
        handleSocketLoss("连接已断开，正在重连…");
      });
      task.onError(() => {
        handleSocketLoss("群聊连接异常，正在重连…");
      });
    } catch (error) {
      handleSocketLoss(
        `${readableError(error, "群聊连接失败")}，消息将定时刷新。`,
      );
    }
  }

  function reconnectRealtime(): void {
    if (realtimeState.value === "online") return;
    clearReconnectTimer();
    reconnectAttempt = 0;
    realtimeState.value = "idle";
    void ensureRealtime();
  }

  function clearActionError(): void {
    actionError.value = "";
  }

  function handleRealtimeFrame(raw: unknown): void {
    handleSocketMessage(raw);
  }

  return {
    chatStatus,
    conversations,
    conversationsError,
    roomStatus,
    roomErrors,
    roomMeta,
    messages,
    pendingSends,
    actionError,
    readError,
    realtimeState,
    realtimeMessage,
    activeGroupId,
    unreadByGroup,
    totalUnread,
    maxTextLength,
    maxImageBytes,
    conversationFor,
    statusFor,
    errorFor,
    metaFor,
    messagesFor,
    hasMoreFor,
    isLoadingOlderFor,
    pendingFor,
    reportsStatusFor,
    reportsFor,
    reportsErrorFor,
    reportsHasMoreFor,
    isReportActionPending,
    reportActionError,
    loadConversations,
    loadChatStatus,
    loadRoom,
    loadOlder,
    backfill,
    openRoom,
    closeRoom,
    markRead,
    sendText,
    sendImage,
    retrySend,
    reportMessage,
    loadReports,
    resolveReport,
    reconnectRealtime,
    clearActionError,
    handleRealtimeFrame,
  };
});
