import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  chatMessageQuery,
  chatReportQuery,
  createChatWsTicket,
  getChatStatus,
  getGroupChat,
  listChatConversations,
  listChatMessages,
  listChatReports,
  markChatRead,
  reportChatMessage,
  resolveChatImageUrl,
  resolveChatReport,
  sendChatMessage,
  uploadChatImage,
} from "@/services/chat";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));

describe("chat service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "request-chat" },
    });
    vi.mocked(upload).mockResolvedValue({
      data: {
        file_id: "file-1",
        content_type: "image/jpeg",
        size_bytes: 10,
        moderation_status: "pending",
        trace_id: "trace-1",
      },
      meta: { request_id: "request-chat" },
    });
  });

  it("builds message query strings with cursor and bounded page size", () => {
    expect(chatMessageQuery()).toBe("page_size=20");
    expect(chatMessageQuery({ cursor: "a b", page_size: 30 })).toBe(
      "cursor=a%20b&page_size=30",
    );
  });

  it("uses the governed chat endpoints and sends idempotent client ids", async () => {
    await getChatStatus();
    await listChatConversations();
    await getGroupChat("group 1");
    await listChatMessages("group-1", { cursor: "next page", page_size: 30 });
    await sendChatMessage("group-1", {
      client_message_id: "client-text",
      message_type: "text",
      text: "hello",
    });
    await sendChatMessage("group-1", {
      client_message_id: "client-image",
      message_type: "image",
      image_file_id: "file-1",
    });
    await markChatRead("group-1", "message-1");
    await reportChatMessage("group-1", "message 1", "垃圾信息");
    await createChatWsTicket();
    await uploadChatImage("group-1", "/tmp/chat.jpg");

    expect(request).toHaveBeenNthCalledWith(1, { path: "/chat/status" });
    expect(request).toHaveBeenNthCalledWith(2, { path: "/chat/conversations" });
    expect(request).toHaveBeenNthCalledWith(3, {
      path: "/groups/group%201/chat",
    });
    expect(request).toHaveBeenNthCalledWith(4, {
      path: "/groups/group-1/messages?cursor=next%20page&page_size=30",
    });
    expect(request).toHaveBeenNthCalledWith(5, {
      path: "/groups/group-1/messages",
      method: "POST",
      data: {
        client_message_id: "client-text",
        message_type: "text",
        text: "hello",
      },
      idempotencyKey: "client-text",
    });
    expect(request).toHaveBeenNthCalledWith(6, {
      path: "/groups/group-1/messages",
      method: "POST",
      data: {
        client_message_id: "client-image",
        message_type: "image",
        image_file_id: "file-1",
      },
      idempotencyKey: "client-image",
    });
    expect(request).toHaveBeenNthCalledWith(7, {
      path: "/groups/group-1/read",
      method: "POST",
      data: { last_message_id: "message-1" },
    });
    expect(request).toHaveBeenNthCalledWith(8, {
      path: "/groups/group-1/messages/message%201/report",
      method: "POST",
      data: { reason: "垃圾信息" },
    });
    expect(request).toHaveBeenNthCalledWith(9, {
      path: "/chat/ws-ticket",
      method: "POST",
    });
    expect(upload).toHaveBeenCalledWith({
      path: "/groups/group-1/images",
      filePath: "/tmp/chat.jpg",
    });
  });

  it("keeps absolute image urls and ignores empty ones", () => {
    expect(resolveChatImageUrl(null)).toBe("");
    expect(
      resolveChatImageUrl("https://cdn.example.test/chat/image.jpg"),
    ).toBe("https://cdn.example.test/chat/image.jpg");
  });

  it("builds report queries and resolves reports through the grouped endpoints", async () => {
    expect(chatReportQuery()).toBe("status=pending&page_size=20");
    expect(
      chatReportQuery({ status: "handled", cursor: "next page", page_size: 10 }),
    ).toBe("status=handled&cursor=next%20page&page_size=10");

    await listChatReports("group 1", {
      status: "pending",
      cursor: "next page",
      page_size: 10,
    });
    await resolveChatReport("group-1", "report 1", "hide", "包含隐私信息");
    await resolveChatReport("group-1", "report-2", "dismiss");

    expect(request).toHaveBeenNthCalledWith(1, {
      path: "/groups/group%201/reports?status=pending&cursor=next%20page&page_size=10",
    });
    expect(request).toHaveBeenNthCalledWith(2, {
      path: "/groups/group-1/reports/report%201/actions/resolve",
      method: "POST",
      data: { action: "hide", reason: "包含隐私信息" },
    });
    expect(request).toHaveBeenNthCalledWith(3, {
      path: "/groups/group-1/reports/report-2/actions/resolve",
      method: "POST",
      data: { action: "dismiss" },
    });
  });
});
