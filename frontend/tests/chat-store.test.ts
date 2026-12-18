import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";

import { ApiClientError } from "@/api/response";
import {
  createChatWsTicket,
  getChatStatus,
  getGroupChat,
  listChatConversations,
  listChatMessages,
  listChatReports,
  markChatRead,
  resolveChatReport,
  sendChatMessage,
  uploadChatImage,
} from "@/services/chat";
import { useChatStore } from "@/stores/chat";
import type { ChatMessageData } from "@/services/chat";

vi.mock("@/services/chat", () => ({
  buildChatSocketUrl: vi.fn(() => ""),
  createChatWsTicket: vi.fn(),
  getChatStatus: vi.fn(),
  getGroupChat: vi.fn(),
  listChatConversations: vi.fn(),
  listChatMessages: vi.fn(),
  listChatReports: vi.fn(),
  markChatRead: vi.fn(),
  reportChatMessage: vi.fn(),
  resolveChatReport: vi.fn(),
  sendChatMessage: vi.fn(),
  uploadChatImage: vi.fn(),
}));

function deferred<T>() {
  let resolve: (value: T) => void = () => undefined;
  let reject: (reason?: unknown) => void = () => undefined;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
}

function serverMessage(
  overrides: Partial<ChatMessageData> = {},
): ChatMessageData {
  return {
    message_id: "message-1",
    group_id: "group-1",
    client_message_id: "client-1",
    sender_user_id: "user-other",
    sender_name: "张三",
    message_type: "text",
    text: "历史消息",
    image_url: null,
    moderation_status: "approved",
    created_at: "2026-10-25T08:00:00Z",
    ...overrides,
  };
}

let store: ReturnType<typeof useChatStore> | null = null;

function createTestStore(): ReturnType<typeof useChatStore> {
  const chat = useChatStore();
  store = chat;
  return chat;
}

describe("chat store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.resetAllMocks();
    vi.mocked(getChatStatus).mockResolvedValue({
      enabled: false,
      transport: "local",
      max_text_length: 2000,
      max_image_bytes: 5 * 1024 * 1024,
    });
    vi.mocked(getGroupChat).mockResolvedValue({
      group_id: "group-1",
      group_name: "夜班巡检组",
      member_count: 3,
      can_read: true,
      can_send: true,
      read_only: false,
      unread_count: 0,
    });
    vi.mocked(listChatMessages).mockResolvedValue({
      items: [],
      next_cursor: null,
      has_more: false,
    });
    vi.mocked(listChatConversations).mockResolvedValue({ items: [] });
    vi.mocked(markChatRead).mockResolvedValue({
      group_id: "group-1",
      last_read_message_id: "message-1",
      read_at: "2026-10-25T08:01:00Z",
      unread_count: 0,
    });
    vi.mocked(createChatWsTicket).mockResolvedValue({
      ticket: "ticket",
      expires_at: "2026-10-25T08:05:00Z",
      ws_path: "/api/v1/chat/ws",
    });
  });

  afterEach(() => {
    store?.closeRoom("group-1");
    store?.closeRoom("group-2");
    store = null;
  });

  it("loads a room, keeps newest 200 messages and clears unread", async () => {
    vi.mocked(getGroupChat).mockResolvedValue({
      group_id: "group-1",
      group_name: "夜班巡检组",
      member_count: 3,
      can_read: true,
      can_send: true,
      read_only: false,
      unread_count: 2,
    });
    const items = Array.from({ length: 240 }, (_value, index) =>
      serverMessage({
        message_id: `message-${index}`,
        client_message_id: `client-${index}`,
        created_at: new Date(
          Date.UTC(2026, 0, 1, 0, index),
        ).toISOString(),
      }),
    );
    vi.mocked(listChatMessages).mockResolvedValue({
      items: [...items].reverse(),
      next_cursor: "next-page",
      has_more: true,
    });

    const chat = createTestStore();
    await chat.loadRoom("group-1");

    expect(chat.statusFor("group-1")).toBe("ready");
    expect(chat.messagesFor("group-1")).toHaveLength(200);
    expect(chat.messagesFor("group-1")[199]?.message_id).toBe("message-239");
    expect(chat.hasMoreFor("group-1")).toBe(true);
    expect(chat.metaFor("group-1")?.unread_count).toBe(0);
    expect(markChatRead).toHaveBeenCalledWith("group-1", "message-239");
  });

  it("keeps unread counts from conversations and clears them after markRead", async () => {
    vi.mocked(listChatConversations).mockResolvedValue({
      items: [
        {
          group_id: "group-1",
          unread_count: 3,
          can_send: true,
          last_message: {
            message_id: "message-1",
            sender_name: "张三",
            message_type: "text",
            preview: "今晚巡检",
            created_at: "2026-10-25T08:00:00Z",
          },
        },
      ],
    });
    const chat = createTestStore();
    await chat.loadConversations();
    expect(chat.conversationFor("group-1")?.unread_count).toBe(3);
    expect(chat.totalUnread).toBe(3);

    vi.mocked(listChatMessages).mockResolvedValue({
      items: [serverMessage()],
      next_cursor: null,
      has_more: false,
    });
    await chat.loadRoom("group-1");
    await chat.markRead("group-1", "message-1");
    await vi.waitFor(() =>
      expect(chat.conversationFor("group-1")?.unread_count).toBe(0),
    );
    expect(chat.totalUnread).toBe(0);
  });

  it("shows an optimistic message immediately and replaces it after send", async () => {
    const chat = createTestStore();
    await chat.loadRoom("group-1");
    const pendingResponse = deferred<ChatMessageData>();
    vi.mocked(sendChatMessage).mockReturnValueOnce(pendingResponse.promise);

    const sending = chat.sendText("group-1", "收到，马上到");
    const optimistic = chat
      .messagesFor("group-1")
      .find((message) => message.text === "收到，马上到");
    expect(optimistic?.local_state).toBe("sending");
    expect(optimistic?.message_id.startsWith("local:")).toBe(true);
    expect(optimistic?.client_message_id).toBeTruthy();
    expect(chat.pendingFor(optimistic?.client_message_id ?? "")?.status).toBe(
      "sending",
    );

    pendingResponse.resolve(
      serverMessage({
        message_id: "server-message",
        client_message_id: optimistic?.client_message_id ?? "",
        text: "收到，马上到",
      }),
    );
    await expect(sending).resolves.toBe(true);

    const sent = chat
      .messagesFor("group-1")
      .find((message) => message.text === "收到，马上到");
    expect(sent?.local_state).toBe("sent");
    expect(sent?.message_id).toBe("server-message");
    expect(sent?.message_id.startsWith("local:")).toBe(false);
    expect(
      chat.pendingFor(optimistic?.client_message_id ?? ""),
    ).toBeNull();
  });

  it("keeps a failed message and retries with the same client message id", async () => {
    const chat = createTestStore();
    await chat.loadRoom("group-1");
    vi.mocked(sendChatMessage).mockRejectedValueOnce(new Error("网络不可用"));

    await expect(chat.sendText("group-1", "这条会失败")).resolves.toBe(false);
    const failed = chat
      .messagesFor("group-1")
      .find((message) => message.text === "这条会失败");
    expect(failed?.local_state).toBe("failed");
    expect(failed?.client_message_id).toBeTruthy();
    expect(chat.pendingFor(failed?.client_message_id ?? "")?.status).toBe(
      "failed",
    );
    expect(chat.actionError).toContain("网络不可用");

    vi.mocked(sendChatMessage).mockResolvedValueOnce(
      serverMessage({
        message_id: "server-retried",
        client_message_id: failed?.client_message_id ?? "",
        text: "这条会失败",
      }),
    );
    await expect(
      chat.retrySend("group-1", failed?.client_message_id ?? ""),
    ).resolves.toBe(true);

    const retried = chat
      .messagesFor("group-1")
      .find((message) => message.client_message_id === failed?.client_message_id);
    expect(retried?.local_state).toBe("sent");
    expect(retried?.message_id).toBe("server-retried");
    expect(sendChatMessage).toHaveBeenCalledTimes(2);
    expect(vi.mocked(sendChatMessage).mock.calls[1]?.[2]).toBe(
      failed?.client_message_id,
    );
  });

  it("marks a pending image as sent, then approved when message.updated arrives", async () => {
    const chat = createTestStore();
    await chat.loadRoom("group-1");
    vi.mocked(uploadChatImage).mockResolvedValue({
      file_id: "file-image-1",
      content_type: "image/png",
      size_bytes: 1024,
      moderation_status: "pending",
      trace_id: "trace-image-1",
    });
    vi.mocked(sendChatMessage).mockImplementationOnce(async (_groupId, input) =>
      serverMessage({
        message_id: "server-image-1",
        client_message_id: input.client_message_id,
        sender_user_id: "user-self",
        sender_name: "我",
        message_type: "image",
        text: null,
        image_url: null,
        moderation_status: "pending",
      }),
    );

    await expect(chat.sendImage("group-1", "/tmp/pending.png", 1024)).resolves.toBe(
      true,
    );
    const pending = chat
      .messagesFor("group-1")
      .find((message) => message.message_id === "server-image-1");
    expect(pending?.moderation_status).toBe("pending");
    expect(pending?.local_state).toBe("sent");
    await expect(
      chat.retrySend("group-1", pending?.client_message_id ?? ""),
    ).resolves.toBe(false);

    chat.handleRealtimeFrame(
      JSON.stringify({
        type: "message.updated",
        data: serverMessage({
          message_id: "server-image-1",
          client_message_id: pending?.client_message_id ?? "",
          sender_user_id: "user-self",
          sender_name: "我",
          message_type: "image",
          text: null,
          image_url: "https://cdn.example.test/chat/signed-image.png",
          moderation_status: "approved",
        }),
      }),
    );

    const approved = chat
      .messagesFor("group-1")
      .find((message) => message.message_id === "server-image-1");
    expect(approved?.moderation_status).toBe("approved");
    expect(approved?.image_url).toBe(
      "https://cdn.example.test/chat/signed-image.png",
    );
    expect(approved?.local_image_path).toBeNull();
    expect(approved?.local_state).toBe("sent");
  });

  it("marks a pending image as rejected and never exposes a retry state", async () => {
    const chat = createTestStore();
    await chat.loadRoom("group-1");
    vi.mocked(uploadChatImage).mockResolvedValue({
      file_id: "file-image-2",
      content_type: "image/png",
      size_bytes: 2048,
      moderation_status: "pending",
      trace_id: "trace-image-2",
    });
    vi.mocked(sendChatMessage).mockImplementationOnce(async (_groupId, input) =>
      serverMessage({
        message_id: "server-image-2",
        client_message_id: input.client_message_id,
        sender_user_id: "user-self",
        sender_name: "我",
        message_type: "image",
        text: null,
        image_url: null,
        moderation_status: "pending",
      }),
    );

    await chat.sendImage("group-1", "/tmp/rejected.png", 2048);
    const pending = chat
      .messagesFor("group-1")
      .find((message) => message.message_id === "server-image-2");

    chat.handleRealtimeFrame(
      JSON.stringify({
        type: "message.updated",
        data: serverMessage({
          message_id: "server-image-2",
          client_message_id: pending?.client_message_id ?? "",
          sender_user_id: "user-self",
          sender_name: "我",
          message_type: "image",
          text: null,
          image_url: null,
          moderation_status: "rejected",
        }),
      }),
    );

    const rejected = chat
      .messagesFor("group-1")
      .find((message) => message.message_id === "server-image-2");
    expect(rejected?.moderation_status).toBe("rejected");
    expect(rejected?.image_url).toBeNull();
    expect(rejected?.local_state).toBe("sent");
    expect(rejected?.local_state).not.toBe("failed");
    await expect(
      chat.retrySend("group-1", rejected?.client_message_id ?? ""),
    ).resolves.toBe(false);
  });

  it("does not offer retry when the image message POST is rejected", async () => {
    const chat = createTestStore();
    await chat.loadRoom("group-1");
    vi.mocked(uploadChatImage).mockResolvedValue({
      file_id: "file-image-rejected",
      content_type: "image/png",
      size_bytes: 1024,
      moderation_status: "pending",
      trace_id: "trace-image-rejected",
    });
    vi.mocked(sendChatMessage).mockRejectedValueOnce(
      new ApiClientError({
        statusCode: 422,
        code: "CONTENT_REJECTED",
        message: "图片未通过审核",
        requestId: "request-rejected",
        details: {},
      }),
    );

    await expect(
      chat.sendImage("group-1", "/tmp/rejected-post.png", 1024),
    ).resolves.toBe(false);
    const rejected = chat
      .messagesFor("group-1")
      .find((message) => message.message_type === "image");
    expect(rejected?.moderation_status).toBe("rejected");
    expect(rejected?.local_state).toBe("sent");
    expect(chat.actionError).toContain("未通过审核");
    await expect(
      chat.retrySend("group-1", rejected?.client_message_id ?? ""),
    ).resolves.toBe(false);
  });

  it("uses the backend 5MB image limit and rejects larger files", async () => {
    const chat = createTestStore();
    await chat.loadChatStatus();
    expect(chat.maxImageBytes).toBe(5 * 1024 * 1024);

    await expect(
      chat.sendImage("group-1", "/tmp/too-large.png", 5 * 1024 * 1024 + 1),
    ).resolves.toBe(false);
    expect(chat.actionError).toContain("5MB");

    vi.mocked(uploadChatImage).mockResolvedValue({
      file_id: "file-image-3",
      content_type: "image/png",
      size_bytes: 5 * 1024 * 1024,
      moderation_status: "pending",
      trace_id: "trace-image-3",
    });
    vi.mocked(sendChatMessage).mockImplementationOnce(async (_groupId, input) =>
      serverMessage({
        message_id: "server-image-3",
        client_message_id: input.client_message_id,
        message_type: "image",
        text: null,
        image_url: null,
        moderation_status: "pending",
      }),
    );
    await expect(
      chat.sendImage("group-1", "/tmp/limit.png", 5 * 1024 * 1024),
    ).resolves.toBe(true);
  });

  it("loads pending reports and removes a report after hiding its message", async () => {
    vi.mocked(listChatReports).mockResolvedValue({
      items: [
        {
          report_id: "report-1",
          message_id: "message-1",
          reporter_user_id: "user-reporter",
          reporter_name: "张三",
          reason: "包含未经核实的信息",
          status: "pending",
          created_at: "2026-10-25T08:00:00Z",
          message: { type: "text", preview: "东门门禁需要核实" },
        },
      ],
      next_cursor: null,
      has_more: false,
    });
    vi.mocked(resolveChatReport).mockResolvedValue({
      report_id: "report-1",
      status: "handled",
    });
    const chat = createTestStore();

    await chat.loadReports("group-1");
    expect(chat.reportsStatusFor("group-1")).toBe("ready");
    expect(chat.reportsFor("group-1")).toHaveLength(1);
    expect(listChatReports).toHaveBeenCalledWith("group-1", {
      status: "pending",
      page_size: 20,
    });

    await expect(chat.resolveReport("group-1", "report-1", "hide")).resolves.toBe(
      true,
    );
    expect(resolveChatReport).toHaveBeenCalledWith(
      "group-1",
      "report-1",
      "hide",
    );
    expect(chat.reportsFor("group-1")).toHaveLength(0);
    expect(chat.reportsStatusFor("group-1")).toBe("empty");
  });

  it("maps forbidden report list responses to no-permission", async () => {
    vi.mocked(listChatReports).mockRejectedValue(
      new ApiClientError({
        statusCode: 403,
        code: "FORBIDDEN",
        message: "没有举报处理权限",
        requestId: "request-report",
        details: {},
      }),
    );
    const chat = createTestStore();
    await chat.loadReports("group-1");
    expect(chat.reportsStatusFor("group-1")).toBe("no-permission");
    expect(chat.reportsErrorFor("group-1")).toContain("没有举报处理权限");
  });

  it("blocks sending in a read-only group and falls back to polling when realtime is disabled", async () => {
    vi.mocked(getGroupChat).mockResolvedValue({
      group_id: "group-1",
      group_name: "停用群组",
      member_count: 2,
      can_read: true,
      can_send: false,
      read_only: true,
      unread_count: 0,
    });
    const chat = createTestStore();
    await chat.openRoom("group-1");

    await expect(chat.sendText("group-1", "不应该发出去")).resolves.toBe(false);
    expect(chat.messagesFor("group-1")).toHaveLength(0);
    expect(chat.actionError).toContain("停用");
    await vi.waitFor(() => expect(chat.realtimeState).toBe("disabled"));
    expect(chat.realtimeMessage).toContain("定时刷新");
  });
});
