import { expect, test, type Page, type Route } from "@playwright/test";
import path from "node:path";

import { shootWithRetry } from "./support/screenshot";

/**
 * 群聊 H5 验收（本地群聊切片，契约见 .planning/2026-10-25-group-chat-im-design/chat-contract.md）。
 *
 * 所有数据均为明显虚构的验收夹具，不连接真实后端、不包含真实个人信息或令牌。
 * 实时链路使用 Playwright 1.59 的 page.routeWebSocket 完整 mock `/api/v1/chat/ws*`；
 * 若该 API 不可用，可改为让 `/chat/status` 返回 enabled=false 走 store 的轮询兜底
 * （聊天页会显示「实时连接不可用，消息将定时刷新。」）。
 */
const API_BASE = "http://127.0.0.1:8000/api/v1";
const evidence = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20261025-group-chat/ui",
);

const tenantId = "9a111111-1111-4111-8111-111111111111";
const communityId = "9a222222-2222-4222-8222-222222222222";
const SELF_USER_ID = "chat-fixture-user-0001";
const REFRESH_TOKEN = "chat-fixture-refresh-token-not-a-real-credential";

/** 1x1 PNG，仅用于让图片消息能真实渲染出来。 */
const PNG_1X1 = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

const GROUP_OWNER = "grp-owner-0001";
const GROUP_JOINED = "grp-joined-0002";
const GROUP_MANAGED = "grp-managed-0003";
const GROUP_INACTIVE = "grp-inactive-0004";
const GROUP_LOCKED = "grp-locked-0005";
const GROUP_ERROR = "grp-error-0006";
const GROUP_EMPTY = "grp-empty-0007";

type ChatMessageFixture = {
  message_id: string;
  group_id: string;
  client_message_id: string;
  sender_user_id: string;
  sender_name: string;
  message_type: "text" | "image";
  text: string | null;
  image_url: string | null;
  moderation_status: "approved" | "pending" | "rejected";
  created_at: string;
};

type ChatReportFixture = {
  report_id: string;
  message_id: string;
  reporter_user_id: string;
  reporter_name: string;
  reason: string;
  status: "pending" | "handled" | "dismissed";
  created_at: string;
  message: { type: "text" | "image"; preview: string };
};

type ChatMetaFixture = {
  group_id: string;
  group_name: string;
  member_count: number;
  can_read: boolean;
  can_send: boolean;
  read_only: boolean;
  unread_count: number;
};

type RoomFixture = {
  meta: ChatMetaFixture;
  /** 服务端按最新在前返回；前端 store 内部会重新排序。 */
  messages: ChatMessageFixture[];
  metaError?: { status: number; code: string; message: string };
  metaDelayMs?: number;
};

type ConversationFixture = {
  group_id: string;
  unread_count: number;
  can_send: boolean;
  last_message: {
    message_id: string;
    sender_name: string;
    message_type: "text" | "image";
    preview: string;
    created_at: string;
  } | null;
};

type RecordedMessagePost = {
  groupId: string;
  idempotencyKey: string;
  body: Record<string, unknown>;
};

type ChatState = {
  status: {
    enabled: boolean;
    transport: string;
    max_text_length: number;
    max_image_bytes: number;
  };
  conversations: ConversationFixture[];
  rooms: Record<string, RoomFixture>;
  messagePosts: RecordedMessagePost[];
  uploads: Array<{ groupId: string; contentType: string }>;
  readCalls: Array<{ groupId: string; body: Record<string, unknown> }>;
  events: string[];
  messagePostDelayMs: number;
  messageSequence: number;
  wsTickets: number;
  imageModeration: "approved" | "pending";
  reports: ChatReportFixture[];
  reportActions: Array<{ groupId: string; reportId: string; body: Record<string, unknown> }>;
  reportsDelayMs: number;
};

function isoAt(daysAgo: number, hour: number, minute: number): string {
  const at = new Date();
  at.setDate(at.getDate() - daysAgo);
  at.setHours(hour, minute, 0, 0);
  return at.toISOString();
}

function imageUrl(fileId: string): string {
  return `${API_BASE}/chat/images/${fileId}?token=fake-chat-image-token`;
}

function textMessage(
  groupId: string,
  id: string,
  senderId: string,
  senderName: string,
  text: string,
  createdAt: string,
): ChatMessageFixture {
  return {
    message_id: id,
    group_id: groupId,
    client_message_id: `client-${id}`,
    sender_user_id: senderId,
    sender_name: senderName,
    message_type: "text",
    text,
    image_url: null,
    moderation_status: "approved",
    created_at: createdAt,
  };
}

function activeMeta(groupId: string, groupName: string, unread: number): ChatMetaFixture {
  return {
    group_id: groupId,
    group_name: groupName,
    member_count: 4,
    can_read: true,
    can_send: true,
    read_only: false,
    unread_count: unread,
  };
}

function createState(): ChatState {
  const joinedMessages: ChatMessageFixture[] = [
    {
      message_id: "msg-image-03",
      group_id: GROUP_JOINED,
      client_message_id: "client-msg-image-03",
      sender_user_id: "fixture-user-li",
      sender_name: "李四",
      message_type: "image",
      text: null,
      image_url: imageUrl("file-chat-fixture-01"),
      moderation_status: "approved",
      created_at: isoAt(0, 9, 20),
    },
    textMessage(
      GROUP_JOINED,
      "msg-text-02",
      SELF_USER_ID,
      "虚构验收员",
      "收到，我现在去处理",
      isoAt(0, 9, 10),
    ),
    textMessage(
      GROUP_JOINED,
      "msg-text-01",
      "fixture-user-zhang",
      "张三",
      "昨天巡楼发现 3 楼消防通道堆物",
      isoAt(1, 16, 40),
    ),
  ];

  return {
    status: {
      enabled: true,
      transport: "local",
      max_text_length: 2000,
      max_image_bytes: 5 * 1024 * 1024,
    },
    conversations: [
      {
        group_id: GROUP_JOINED,
        unread_count: 3,
        can_send: true,
        last_message: {
          message_id: "msg-image-03",
          sender_name: "张三",
          message_type: "text",
          preview: "明天上午九点巡楼",
          created_at: isoAt(0, 9, 0),
        },
      },
      {
        group_id: GROUP_MANAGED,
        unread_count: 0,
        can_send: true,
        last_message: {
          message_id: "msg-managed-01",
          sender_name: "李四",
          message_type: "image",
          preview: "夜间巡检照片",
          created_at: isoAt(1, 21, 30),
        },
      },
      {
        group_id: GROUP_OWNER,
        unread_count: 0,
        can_send: true,
        last_message: null,
      },
      {
        group_id: GROUP_INACTIVE,
        unread_count: 1,
        can_send: false,
        last_message: {
          message_id: "msg-inactive-01",
          sender_name: "王五",
          message_type: "text",
          preview: "群组停用前的最后一条消息",
          created_at: isoAt(2, 10, 0),
        },
      },
    ],
    rooms: {
      [GROUP_OWNER]: {
        meta: activeMeta(GROUP_OWNER, "水岸庄园物业群", 0),
        messages: [
          textMessage(
            GROUP_OWNER,
            "msg-owner-01",
            "fixture-user-zhang",
            "张三",
            "负责人组只有一条历史消息",
            isoAt(0, 8, 30),
          ),
        ],
      },
      [GROUP_JOINED]: {
        meta: activeMeta(GROUP_JOINED, "绿化养护组", 3),
        messages: joinedMessages,
      },
      [GROUP_MANAGED]: {
        meta: activeMeta(GROUP_MANAGED, "夜班巡检组", 0),
        messages: [
          textMessage(
            GROUP_MANAGED,
            "msg-managed-01",
            "fixture-user-li",
            "李四",
            "夜间巡检已经完成",
            isoAt(1, 21, 30),
          ),
        ],
      },
      [GROUP_INACTIVE]: {
        meta: {
          group_id: GROUP_INACTIVE,
          group_name: "旧车队组",
          member_count: 2,
          can_read: true,
          can_send: false,
          read_only: true,
          unread_count: 0,
        },
        messages: [
          textMessage(
            GROUP_INACTIVE,
            "msg-inactive-01",
            "fixture-user-wang",
            "王五",
            "群组停用前的最后一条消息",
            isoAt(2, 10, 0),
          ),
        ],
      },
      [GROUP_LOCKED]: {
        meta: activeMeta(GROUP_LOCKED, "无权访问组", 0),
        messages: [],
        metaError: {
          status: 404,
          code: "RESOURCE_NOT_FOUND",
          message: "你已不在该群组，或群组已归档。",
        },
      },
      [GROUP_ERROR]: {
        meta: activeMeta(GROUP_ERROR, "故障演练组", 0),
        messages: [],
        metaError: {
          status: 500,
          code: "INTERNAL_ERROR",
          message: "群聊服务暂时不可用，请稍后重试",
        },
      },
      [GROUP_EMPTY]: {
        meta: activeMeta(GROUP_EMPTY, "空消息组", 0),
        messages: [],
        metaDelayMs: 900,
      },
    },
    messagePosts: [],
    uploads: [],
    readCalls: [],
    events: [],
    messagePostDelayMs: 0,
    messageSequence: 0,
    wsTickets: 0,
    imageModeration: "approved",
    reports: [
      {
        report_id: "report-fixture-0001",
        message_id: "msg-managed-01",
        reporter_user_id: "fixture-user-zhang",
        reporter_name: "张三",
        reason: "消息包含未经核实的小区门禁信息",
        status: "pending",
        created_at: isoAt(0, 10, 20),
        message: {
          type: "text",
          preview: "东门门禁临时密码已经发到群里，请大家尽快查看并反馈。",
        },
      },
      {
        report_id: "report-fixture-0002",
        message_id: "msg-managed-02",
        reporter_user_id: "fixture-user-li",
        reporter_name: "李四",
        reason: "重复发送无关图片",
        status: "pending",
        created_at: isoAt(0, 10, 5),
        message: { type: "image", preview: "夜间巡检照片" },
      },
    ],
    reportActions: [],
    reportsDelayMs: 0,
  };
}

const memberships = [
  {
    group_id: GROUP_OWNER,
    group_name: "水岸庄园物业群",
    group_status: "active",
    community_id: communityId,
    community_name: "水岸庄园",
    role_code: "OWNER",
    role_name: "负责人",
    data_scope_type: "COMMUNITY_SET",
    joined_at: "2026-08-01T00:00:00Z",
    is_owner_group: true,
    is_group_owner: false,
    invite_code: "OWN001",
    invite_code_expires_at: "2026-11-01T09:00:00Z",
    invite_code_used_count: 0,
    invite_code_max_uses: 20,
  },
  {
    group_id: GROUP_JOINED,
    group_name: "绿化养护组",
    group_status: "active",
    community_id: communityId,
    community_name: "水岸庄园",
    role_code: "SECURITY_CLEANER",
    role_name: "保洁/保安",
    data_scope_type: "BUILDING_SET",
    joined_at: "2026-08-02T00:00:00Z",
    is_owner_group: false,
    is_group_owner: false,
    invite_code: "GREEN1",
    invite_code_expires_at: "2026-11-01T09:00:00Z",
    invite_code_used_count: 2,
    invite_code_max_uses: 10,
  },
  {
    group_id: GROUP_MANAGED,
    group_name: "夜班巡检组",
    group_status: "active",
    community_id: communityId,
    community_name: "水岸庄园",
    role_code: "SECURITY_CLEANER",
    role_name: "保洁/保安",
    data_scope_type: "BUILDING_SET",
    joined_at: "2026-08-03T00:00:00Z",
    is_owner_group: false,
    is_group_owner: true,
    invite_code: "NIGHT1",
    invite_code_expires_at: "2026-11-01T09:00:00Z",
    invite_code_used_count: 3,
    invite_code_max_uses: 10,
  },
  {
    group_id: GROUP_INACTIVE,
    group_name: "旧车队组",
    group_status: "inactive",
    community_id: communityId,
    community_name: "水岸庄园",
    role_code: "CLERK",
    role_name: "文员",
    data_scope_type: "COMMUNITY_SET",
    joined_at: "2026-08-04T00:00:00Z",
    is_owner_group: false,
    is_group_owner: true,
    invite_code: null,
    invite_code_expires_at: null,
    invite_code_used_count: 0,
    invite_code_max_uses: 0,
  },
];

const managedGroups = [
  {
    group_id: GROUP_OWNER,
    name: "水岸庄园物业群",
    community_id: communityId,
    community_name: "水岸庄园",
    status: "active",
    default_role_code: "OWNER",
    default_role_name: "负责人",
    invite_expires_in_hours: 24,
    invite_max_uses: 20,
    active_member_count: 6,
    active_invitation_count: 1,
    resources: { building_ids: [], shop_ids: [], parking_ledger_ids: [], all_community: true },
    version: 1,
    is_owner_group: true,
    is_group_owner: true,
    invite_code: "OWN001",
    invite_code_expires_at: "2026-11-01T09:00:00Z",
    invite_code_used_count: 0,
    invite_code_max_uses: 20,
    can_delete: false,
  },
  {
    group_id: GROUP_MANAGED,
    name: "夜班巡检组",
    community_id: communityId,
    community_name: "水岸庄园",
    status: "active",
    default_role_code: "SECURITY_CLEANER",
    default_role_name: "保洁/保安",
    invite_expires_in_hours: 12,
    invite_max_uses: 10,
    active_member_count: 4,
    active_invitation_count: 1,
    resources: { building_ids: ["b-1"], shop_ids: [], parking_ledger_ids: [], all_community: false },
    version: 1,
    is_owner_group: false,
    is_group_owner: true,
    invite_code: "NIGHT1",
    invite_code_expires_at: "2026-11-01T09:00:00Z",
    invite_code_used_count: 3,
    invite_code_max_uses: 10,
    can_delete: true,
  },
  {
    group_id: GROUP_INACTIVE,
    name: "旧车队组",
    community_id: communityId,
    community_name: "水岸庄园",
    status: "inactive",
    default_role_code: "CLERK",
    default_role_name: "文员",
    invite_expires_in_hours: 24,
    invite_max_uses: 5,
    active_member_count: 2,
    active_invitation_count: 0,
    resources: { building_ids: [], shop_ids: [], parking_ledger_ids: [], all_community: false },
    version: 1,
    is_owner_group: false,
    is_group_owner: true,
    invite_code: null,
    invite_code_expires_at: null,
    invite_code_used_count: 0,
    invite_code_max_uses: 0,
    can_delete: false,
  },
];

type WsHarness = {
  connections: number;
  sockets: Array<{ send(message: string): void; close(options?: { code?: number; reason?: string }): Promise<void> }>;
};

async function prepare(page: Page, state: ChatState, options: { ws?: boolean } = {}) {
  await page.addInitScript(() => {
    localStorage.setItem(
      "property-auth-refresh-v1",
      JSON.stringify({
        type: "object",
        data: {
          refreshToken: "chat-fixture-refresh-token-not-a-real-credential",
          refreshExpiresAt: Date.now() + 86_400_000,
        },
      }),
    );
  });

  const session = {
    session_id: "chat-fixture-session",
    user_id: SELF_USER_ID,
    tenant_id: tenantId,
    community_id: communityId,
    community_timezone: "Asia/Shanghai",
    business_date: "2026-10-25",
    business_year: 2026,
    role_codes: ["OWNER"],
    permissions: ["building.read", "member.manage", "community.manage"],
    expires_at: "2099-01-01T00:00:00Z",
  };

  const ok = (route: Route, data: unknown, status = 200) =>
    route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify({ data, meta: { request_id: "chat-fixture" } }),
    });

  const fail = (route: Route, status: number, code: string, message: string) =>
    route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify({
        error: {
          code,
          message,
          request_id: `chat-fixture-${status}`,
          details: {},
        },
      }),
    });

  await page.route(`${API_BASE}/**`, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const api = url.pathname.replace("/api/v1", "");
    const method = request.method();

    if (api === "/auth/refresh") {
      return ok(route, {
        access_token: "chat-fixture-access-token-not-real",
        refresh_token: REFRESH_TOKEN,
        expires_at: session.expires_at,
        refresh_expires_at: session.expires_at,
        session,
      });
    }
    if (api === "/auth/session" || api === "/auth/session/scope") return ok(route, session);
    if (api === "/auth/session/scopes") {
      return ok(route, [
        {
          tenant_id: tenantId,
          tenant_name: "虚构验收物业",
          community_id: communityId,
          community_name: "水岸庄园",
          community_timezone: "Asia/Shanghai",
          role_codes: ["OWNER"],
          permissions: session.permissions,
        },
      ]);
    }
    if (api === "/profile") {
      return ok(route, {
        user_id: SELF_USER_ID,
        nickname: "虚构验收员",
        city_code: null,
        avatar_file_id: null,
        default_scope: null,
        version: 1,
      });
    }
    if (api === "/settings") {
      return ok(route, {
        in_app_notifications_enabled: true,
        wechat_notifications_enabled: false,
                version: 1,
      });
    }
    if (api === "/subscription/current") {
      return fail(route, 404, "RESOURCE_NOT_FOUND", "当前物业没有订阅");
    }
    if (api === "/entitlements/current") {
      return ok(route, {
        subscription_id: "sub-chat-fixture",
        tenant_id: tenantId,
        plan_code: "trial",
        subscription_status: "trial",
        access_mode: "full",
        access_ends_at: "2099-01-01T00:00:00Z",
        entitlements: [],
      });
    }
    if (api === "/notifications/unread-count") return ok(route, { count: 0 });
    if (api === "/notifications") {
      return ok(route, { items: [], next_cursor: null, has_more: false });
    }
    if (api === "/profile/groups") return ok(route, memberships);
    if (api === "/profile/access-summary") {
      return ok(route, {
        can_manage_members: true,
        can_manage_roles: true,
        can_manage_groups: true,
        is_tenant_owner: true,
        can_create_groups: true,
      });
    }
    if (api === "/groups" && method === "GET") {
      return ok(route, {
        groups: managedGroups,
        assignable_roles: [{ code: "MANAGER", name: "小区经理" }],
        next_cursor: null,
        has_more: false,
        total_groups: managedGroups.length,
      });
    }
    if (api === "/members") {
      return ok(route, { items: [], next_cursor: null, has_more: false });
    }
    if (api === "/chat/status") return ok(route, state.status);
    if (api === "/chat/conversations") {
      return ok(route, { items: state.conversations });
    }
    if (api === "/chat/ws-ticket" && method === "POST") {
      state.wsTickets += 1;
      return ok(route, {
        ticket: `fixture-ws-ticket-${state.wsTickets}`,
        expires_at: "2099-01-01T00:00:00Z",
        ws_path: "/api/v1/chat/ws",
      });
    }
    if (api.startsWith("/chat/images/")) {
      return route.fulfill({ status: 200, contentType: "image/png", body: PNG_1X1 });
    }

    const chatMatch = /^\/groups\/([^/]+)\/chat$/.exec(api);
    if (chatMatch) {
      const groupId = decodeURIComponent(chatMatch[1] ?? "");
      const room = state.rooms[groupId];
      if (!room) return fail(route, 404, "RESOURCE_NOT_FOUND", "群组不存在或无权访问");
      if (room.metaDelayMs) {
        await new Promise((resolve) => setTimeout(resolve, room.metaDelayMs));
      }
      if (room.metaError) {
        return fail(route, room.metaError.status, room.metaError.code, room.metaError.message);
      }
      return ok(route, room.meta);
    }

    const messagesMatch = /^\/groups\/([^/]+)\/messages$/.exec(api);
    if (messagesMatch) {
      const groupId = decodeURIComponent(messagesMatch[1] ?? "");
      const room = state.rooms[groupId];
      if (!room) return fail(route, 404, "RESOURCE_NOT_FOUND", "群组不存在或无权访问");
      if (method === "GET") {
        return ok(route, {
          items: room.messages,
          next_cursor: null,
          has_more: false,
        });
      }
      if (method === "POST") {
        const body = JSON.parse(request.postData() ?? "{}") as Record<string, unknown>;
        state.messagePosts.push({
          groupId,
          idempotencyKey: request.headers()["idempotency-key"] ?? "",
          body,
        });
        state.events.push("message");
        if (state.messagePostDelayMs > 0) {
          await new Promise((resolve) => setTimeout(resolve, state.messagePostDelayMs));
        }
        state.messageSequence += 1;
        const isImage = body.message_type === "image";
        const fileId = typeof body.image_file_id === "string" ? body.image_file_id : "file-chat-fixture-01";
        const moderationStatus = isImage ? state.imageModeration : "approved";
        return ok(
          route,
          {
            message_id: `srv-message-${state.messageSequence}`,
            group_id: groupId,
            client_message_id: body.client_message_id,
            sender_user_id: SELF_USER_ID,
            sender_name: "虚构验收员",
            message_type: isImage ? "image" : "text",
            text: isImage ? null : body.text,
            image_url:
              isImage && moderationStatus === "approved" ? imageUrl(fileId) : null,
            moderation_status: moderationStatus,
            created_at: new Date().toISOString(),
          },
          201,
        );
      }
    }

    const imagesMatch = /^\/groups\/([^/]+)\/images$/.exec(api);
    if (imagesMatch && method === "POST") {
      const groupId = decodeURIComponent(imagesMatch[1] ?? "");
      state.uploads.push({
        groupId,
        contentType: request.headers()["content-type"] ?? "",
      });
      state.events.push("upload");
      return ok(route, {
        file_id: "file-chat-fixture-01",
        content_type: "image/png",
        size_bytes: PNG_1X1.length,
        moderation_status: "pending",
        trace_id: "trace-chat-fixture-01",
      });
    }

    const reportsMatch = /^\/groups\/([^/]+)\/reports$/.exec(api);
    if (reportsMatch && method === "GET") {
      const groupId = decodeURIComponent(reportsMatch[1] ?? "");
      if (groupId === GROUP_LOCKED) {
        return fail(route, 403, "FORBIDDEN", "没有举报处理权限");
      }
      if (state.reportsDelayMs > 0) {
        await new Promise((resolve) => setTimeout(resolve, state.reportsDelayMs));
      }
      const status = url.searchParams.get("status") ?? "pending";
      return ok(route, {
        items: state.reports.filter((report) => report.status === status),
        next_cursor: null,
        has_more: false,
      });
    }

    const reportActionMatch =
      /^\/groups\/([^/]+)\/reports\/([^/]+)\/actions\/resolve$/.exec(api);
    if (reportActionMatch && method === "POST") {
      const groupId = decodeURIComponent(reportActionMatch[1] ?? "");
      const reportId = decodeURIComponent(reportActionMatch[2] ?? "");
      const body = JSON.parse(request.postData() ?? "{}") as Record<string, unknown>;
      state.reportActions.push({ groupId, reportId, body });
      const report = state.reports.find((item) => item.report_id === reportId);
      if (report) {
        report.status = body.action === "hide" ? "handled" : "dismissed";
      }
      return ok(route, {
        report_id: reportId,
        status: report?.status ?? "handled",
      });
    }

    const readMatch = /^\/groups\/([^/]+)\/read$/.exec(api);
    if (readMatch && method === "POST") {
      const groupId = decodeURIComponent(readMatch[1] ?? "");
      const body = JSON.parse(request.postData() ?? "{}") as Record<string, unknown>;
      state.readCalls.push({ groupId, body });
      state.conversations = state.conversations.map((item) =>
        item.group_id === groupId ? { ...item, unread_count: 0 } : item,
      );
      return ok(route, {
        group_id: groupId,
        last_read_message_id: body.last_message_id ?? "",
        read_at: new Date().toISOString(),
        unread_count: 0,
      });
    }

    return ok(route, {});
  });

  const wsHarness: WsHarness = { connections: 0, sockets: [] };
  if (options.ws !== false) {
    await page.routeWebSocket(/\/api\/v1\/chat\/ws/, (ws) => {
      wsHarness.connections += 1;
      wsHarness.sockets.push(ws);
      ws.onMessage((message) => {
        const text = typeof message === "string" ? message : message.toString("utf8");
        try {
          const frame = JSON.parse(text) as { type?: string };
          if (frame.type === "ping") ws.send(JSON.stringify({ type: "pong" }));
        } catch {
          // 页面不会发送非 JSON 帧；忽略即可。
        }
      });
      // 等页面注册完 socketTask 回调后再推 ready，避免 mock 抢在监听之前。
      setTimeout(() => {
        try {
          ws.send(JSON.stringify({ type: "ready", data: { user_id: SELF_USER_ID } }));
        } catch {
          // 页面已关闭时忽略。
        }
      }, 50);
    });
  }
  return wsHarness;
}

function shoot(page: Page, name: string) {
  return shootWithRetry(page, evidence, name);
}

async function openGroups(page: Page) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/groups/index");
  await expect(page.getByTestId("group-stats")).toBeVisible();
}

async function openRoom(page: Page, groupId: string, groupName: string) {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(
    `/#/pages/chat/room/index?group_id=${encodeURIComponent(groupId)}&group_name=${encodeURIComponent(groupName)}`,
  );
}

test("群组入口：加入区/管理区行点击进聊天，齿轮仍打开配置与身份面板", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openGroups(page);

  const joinedRow = page
    .getByTestId("joined-group-row")
    .filter({ hasText: "绿化养护组" });
  const managedRow = page
    .getByTestId("managed-group-row")
    .filter({ hasText: "夜班巡检组" });

  // /chat/conversations 的未读与最后消息摘要
  await expect(joinedRow.getByTestId("group-chat-preview")).toContainText(
    "张三：明天上午九点巡楼",
  );
  await expect(joinedRow.getByTestId("group-chat-unread")).toHaveText("3");
  await expect(managedRow.getByTestId("group-chat-preview")).toContainText(
    "李四：[图片]",
  );
  await expect(managedRow.getByTestId("group-chat-unread")).toHaveCount(0);
  await shoot(page, "01-group-entry");

  // 加入区行 → 聊天（点行内图标，避开带 @click.stop 的邀请码 chip 与齿轮）
  await joinedRow.locator(".membership-row__icon").click();
  await expect(page).toHaveURL(
    /#\/pages\/chat\/room\/index\?group_id=grp-joined-0002/,
  );
  await expect(page.getByTestId("chat-page")).toBeVisible();
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await page.goBack();
  await expect(page.getByTestId("group-stats")).toBeVisible();

  // 管理区行 → 聊天
  await managedRow.locator(".group-row__icon").click();
  await expect(page).toHaveURL(
    /#\/pages\/chat\/room\/index\?group_id=grp-managed-0003/,
  );
  await expect(page.locator(".uni-page-head__title")).toHaveText("夜班巡检组");
  await page.goBack();
  await expect(page.getByTestId("group-stats")).toBeVisible();

  // 管理区齿轮 → 原配置面板，不发生路由跳转
  await managedRow.getByTestId("managed-group-editor").click();
  const editor = page.getByTestId("group-editor");
  await expect(editor).toBeVisible();
  await expect(editor).toContainText("夜班巡检组");
  await expect(editor.getByTestId("group-editor-invite")).toContainText("NIGHT1");
  await expect(editor.getByTestId("group-members")).toBeVisible();
  await expect(page).toHaveURL(/#\/pages\/profile\/groups\/index/);
  await page.getByLabel("关闭群组配置").click();
  await expect(editor).toHaveCount(0);

  // 加入区齿轮 → 原成员身份面板
  await joinedRow.getByTestId("joined-group-membership").click();
  await expect(editor).toBeVisible();
  await expect(editor).toContainText("绿化养护组");
  await expect(editor.getByTestId("group-editor-leave")).toBeVisible();
  await expect(editor.getByTestId("group-editor-transfer")).toHaveCount(0);
  await page.getByLabel("关闭群组配置").click();

  // 负责人组齿轮仍是管理入口
  const ownerRow = page
    .getByTestId("joined-group-row")
    .filter({ hasText: "水岸庄园物业群" });
  await ownerRow.getByTestId("owner-group-manage").click();
  await expect(editor).toBeVisible();
  await expect(editor).toContainText("水岸庄园物业群");
  await expect(editor.getByTestId("group-members")).toBeVisible();
});

test("聊天历史：日期分隔、自己/他人、图片消息、成员数", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");

  await expect(page.getByTestId("chat-page")).toBeVisible();
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await expect(page.locator(".chat-header__meta")).toHaveText("4 位成员");

  // 两条日期分隔：昨天、今天
  const dates = page.locator(".chat-date");
  await expect(dates).toHaveCount(2);
  await expect(dates.nth(0)).toHaveText("昨天");
  await expect(dates.nth(1)).toHaveText("今天");

  // 三条消息：他人文本、自己文本、他人图片
  await expect(page.locator(".chat-message")).toHaveCount(3);
  const messages = page.locator(".chat-message");
  await expect(messages.nth(0)).toContainText("张三");
  await expect(messages.nth(0)).toContainText("昨天巡楼发现 3 楼消防通道堆物");
  await expect(messages.nth(1)).toHaveClass(/chat-message--mine/);
  await expect(messages.nth(1)).toContainText("收到，我现在去处理");
  await expect(messages.nth(1).locator(".chat-message__sender")).toHaveCount(0);
  await expect(messages.nth(2)).toContainText("李四");
  const otherImage = messages.nth(2).locator(".chat-bubble__image");
  await expect(otherImage).toBeVisible();
  // uni-app H5 的 image 组件用内层 div 的 background-image 渲染
  await expect(otherImage.locator("div").first()).toHaveAttribute(
    "style",
    /chat\/images\/file-chat-fixture-01/,
  );
  await shoot(page, "02-chat-history");
});

test("发送文本：POST 请求体与 Idempotency-Key 正确，乐观消息成功回显", async ({ page }) => {
  const state = createState();
  state.messagePostDelayMs = 700;
  await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");

  const text = "虚构测试消息：请检查东门门禁";
  await page.locator('[data-testid="chat-composer"] textarea').fill(text);
  await page.getByTestId("chat-send").click();

  // 乐观消息先出现，并处于发送中
  await expect(page.locator(".chat-bubble__text").filter({ hasText: text })).toBeVisible();
  await expect(page.getByText("发送中…")).toBeVisible();

  await expect.poll(() => state.messagePosts.length).toBe(1);
  const post = state.messagePosts[0]!;
  const clientMessageId = post.body.client_message_id;
  expect(typeof clientMessageId).toBe("string");
  expect(clientMessageId).toMatch(
    /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
  );
  expect(post.idempotencyKey).toBe(clientMessageId);
  expect(post.body.message_type).toBe("text");
  expect(post.body.text).toBe(text);
  expect(post.groupId).toBe(GROUP_JOINED);

  // 响应回来后去掉发送中，只剩一条自己消息
  await expect(page.getByText("发送中…")).toHaveCount(0, { timeout: 5_000 });
  await expect(page.locator(".chat-message--mine")).toHaveCount(2);
  await expect(
    page.locator(".chat-message--mine .chat-bubble__text").filter({ hasText: text }),
  ).toHaveCount(1);
  await shoot(page, "03-chat-send-success");
});

test("发送图片：先 upload 再 POST image 消息", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");

  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("chat-pick-image").click();
  const chooser = await chooserPromise;
  await chooser.setFiles({
    name: "fixture-chat-image.png",
    mimeType: "image/png",
    buffer: PNG_1X1,
  });

  await expect.poll(() => state.messagePosts.length).toBe(1);
  expect(state.uploads).toHaveLength(1);
  expect(state.uploads[0]!.groupId).toBe(GROUP_JOINED);
  expect(state.uploads[0]!.contentType).toContain("multipart/form-data");
  // 上传必须先于消息创建；image_file_id 必须来自上传响应
  expect(state.events.slice(0, 2)).toEqual(["upload", "message"]);
  const post = state.messagePosts[0]!;
  expect(post.body.message_type).toBe("image");
  expect(post.body.image_file_id).toBe("file-chat-fixture-01");
  expect(post.idempotencyKey).toBe(post.body.client_message_id);

  const mineImage = page.locator(".chat-message--mine .chat-bubble__image");
  await expect(mineImage).toHaveCount(1);
  // 服务端回显后改用短期签名地址，避免长时间停留时本地 blob 失效
  await expect(mineImage.locator("div").first()).toHaveAttribute(
    "style",
    /chat\/images\/file-chat-fixture-01/,
  );
  await expect(page.locator(".chat-bubble__image-fallback")).toHaveCount(0);
  await shoot(page, "04-chat-image-message");
});

test("图片审核中：pending 显示审核中，message.updated approved 后显示图片", async ({ page }) => {
  const state = createState();
  state.imageModeration = "pending";
  const ws = await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await expect.poll(() => ws.connections).toBe(1);

  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("chat-pick-image").click();
  const chooser = await chooserPromise;
  await chooser.setFiles({
    name: "fixture-pending-image.png",
    mimeType: "image/png",
    buffer: PNG_1X1,
  });

  await expect.poll(() => state.messagePosts.length).toBe(1);
  const post = state.messagePosts[0]!;
  const clientMessageId = post.body.client_message_id as string;
  await expect(page.getByTestId("chat-image-pending")).toBeVisible();
  await expect(page.getByTestId("chat-image-pending")).toContainText("审核中");
  // pending 不展示图片，也不提供“发送失败”重试
  await expect(page.locator(".chat-message--mine .chat-bubble__image")).toHaveCount(0);
  await expect(page.getByTestId("chat-retry")).toHaveCount(0);
  await shoot(page, "12-chat-image-pending");

  ws.sockets[0]!.send(
    JSON.stringify({
      type: "message.updated",
      data: {
        message_id: `srv-message-${state.messageSequence}`,
        group_id: GROUP_JOINED,
        client_message_id: clientMessageId,
        sender_user_id: SELF_USER_ID,
        sender_name: "虚构验收员",
        message_type: "image",
        text: null,
        image_url: imageUrl("file-chat-fixture-01"),
        moderation_status: "approved",
        created_at: new Date().toISOString(),
      },
    }),
  );

  await expect(page.getByTestId("chat-image-pending")).toHaveCount(0);
  const mineImage = page.locator(".chat-message--mine .chat-bubble__image");
  await expect(mineImage).toHaveCount(1);
  await expect(mineImage.locator("div").first()).toHaveAttribute(
    "style",
    /chat\/images\/file-chat-fixture-01/,
  );
  await shoot(page, "13-chat-image-approved");
});

test("图片审核未通过：rejected 显示未通过审核且不可重试", async ({ page }) => {
  const state = createState();
  state.imageModeration = "pending";
  const ws = await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");
  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await expect.poll(() => ws.connections).toBe(1);

  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("chat-pick-image").click();
  const chooser = await chooserPromise;
  await chooser.setFiles({
    name: "fixture-rejected-image.png",
    mimeType: "image/png",
    buffer: PNG_1X1,
  });
  await expect.poll(() => state.messagePosts.length).toBe(1);
  const post = state.messagePosts[0]!;

  ws.sockets[0]!.send(
    JSON.stringify({
      type: "message.updated",
      data: {
        message_id: `srv-message-${state.messageSequence}`,
        group_id: GROUP_JOINED,
        client_message_id: post.body.client_message_id,
        sender_user_id: SELF_USER_ID,
        sender_name: "虚构验收员",
        message_type: "image",
        text: null,
        image_url: null,
        moderation_status: "rejected",
        created_at: new Date().toISOString(),
      },
    }),
  );

  const rejected = page.getByTestId("chat-image-rejected");
  await expect(rejected).toBeVisible();
  await expect(rejected).toContainText("未通过审核");
  await expect(page.locator(".chat-message--mine .chat-bubble__image")).toHaveCount(0);
  await expect(page.getByTestId("chat-retry")).toHaveCount(0);
  await expect(page.locator(".chat-message__state--failed")).toHaveCount(0);
  await shoot(page, "14-chat-image-rejected");
});

test("群组配置：举报处理入口跳转到举报页", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openGroups(page);

  const managedRow = page
    .getByTestId("managed-group-row")
    .filter({ hasText: "夜班巡检组" });
  await managedRow.getByTestId("managed-group-editor").click();
  const editor = page.getByTestId("group-editor");
  await expect(editor.getByTestId("group-reports-entry")).toBeVisible();
  await editor.getByTestId("group-reports-entry").click();
  await expect(page).toHaveURL(
    /#\/pages\/chat\/reports\/index\?group_id=grp-managed-0003/,
  );
  await expect(page.getByTestId("chat-reports-page")).toBeVisible();
  await expect(page.getByTestId("report-row")).toHaveCount(2);
});

test("举报处理页：loading、列表、隐藏与忽略", async ({ page }) => {
  const state = createState();
  state.reportsDelayMs = 600;
  await prepare(page, state);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/chat/reports/index?group_id=grp-managed-0003");

  await expect(page.getByTestId("app-state-loading")).toBeVisible();
  await expect(page.getByTestId("report-row")).toHaveCount(2);
  const rows = page.getByTestId("report-row");
  await expect(rows.nth(0)).toContainText("张三");
  await expect(rows.nth(0)).toContainText("消息包含未经核实的小区门禁信息");
  await expect(rows.nth(0).locator(".report-row__preview-text")).toContainText(
    "东门门禁临时密码",
  );
  await expect(rows.nth(1)).toContainText("李四");
  await expect(rows.nth(1).locator(".report-row__preview-text")).toHaveText("[图片]");
  await shoot(page, "15-chat-reports");

  await rows.nth(0).getByTestId("report-hide").click();
  await expect(page.locator(".uni-modal")).toBeVisible();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByTestId("report-row")).toHaveCount(1);
  await expect.poll(() => state.reportActions.length).toBe(1);
  expect(state.reportActions[0]).toEqual({
    groupId: GROUP_MANAGED,
    reportId: "report-fixture-0001",
    body: { action: "hide" },
  });
  expect(state.reports.find((item) => item.report_id === "report-fixture-0001")?.status).toBe(
    "handled",
  );

  const remaining = page.getByTestId("report-row");
  await remaining.getByTestId("report-dismiss").click();
  await expect(page.locator(".uni-modal")).toBeVisible();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByTestId("report-row")).toHaveCount(0);
  await expect(page.getByTestId("app-state-empty")).toBeVisible();
  await expect.poll(() => state.reportActions.length).toBe(2);
  expect(state.reportActions[1]?.body).toEqual({ action: "dismiss" });
  await shoot(page, "16-chat-reports-empty");
});

test("举报处理页：无权限显示 no-permission", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/pages/chat/reports/index?group_id=${GROUP_LOCKED}`);

  await expect(page.getByTestId("app-state-no-permission")).toBeVisible();
  await expect(page.getByTestId("app-state-no-permission")).toContainText(
    "无法处理该群组举报",
  );
  await expect(page.getByTestId("report-row")).toHaveCount(0);
});

test("未读：群组页展示未读与摘要，进入聊天后调用 read 并清零", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openGroups(page);

  const joinedRow = page
    .getByTestId("joined-group-row")
    .filter({ hasText: "绿化养护组" });
  await expect(joinedRow.getByTestId("group-chat-unread")).toHaveText("3");

  await joinedRow.locator(".membership-row__icon").click();
  await expect(page).toHaveURL(
    /#\/pages\/chat\/room\/index\?group_id=grp-joined-0002/,
  );
  await expect(page.locator(".chat-message")).toHaveCount(3);
  await expect.poll(() => state.readCalls.length).toBeGreaterThan(0);
  const readCall = state.readCalls.find((item) => item.groupId === GROUP_JOINED);
  expect(readCall).toBeTruthy();
  expect(readCall!.body).toEqual({ last_message_id: "msg-image-03" });

  await page.goBack();
  await expect(page.getByTestId("group-stats")).toBeVisible();
  const joinedRowAfter = page
    .getByTestId("joined-group-row")
    .filter({ hasText: "绿化养护组" });
  await expect(joinedRowAfter.getByTestId("group-chat-unread")).toHaveCount(0);
  await expect(joinedRowAfter.getByTestId("group-chat-preview")).toContainText(
    "张三：明天上午九点巡楼",
  );
});

test("加载中与空历史", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_EMPTY, "空消息组");

  await expect(page.getByTestId("chat-loading")).toBeVisible();
  await shoot(page, "09-chat-loading");

  await expect(page.locator(".uni-page-head__title")).toHaveText("空消息组");
  await expect(page.getByText("还没有消息", { exact: true })).toBeVisible();
  await expect(page.locator(".chat-message")).toHaveCount(0);
  await expect(page.getByTestId("chat-composer")).toBeVisible();
  await shoot(page, "10-chat-empty");
});

test("错误 500：显示错误态并可重新加载", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_ERROR, "故障演练组");

  const errorPanel = page.getByTestId("chat-error");
  await expect(errorPanel).toBeVisible();
  await expect(errorPanel).toContainText("群聊加载失败");
  await expect(errorPanel).toContainText("群聊服务暂时不可用，请稍后重试");
  await shoot(page, "08-chat-error");

  delete state.rooms[GROUP_ERROR]!.metaError;
  await page.getByText("重新加载", { exact: true }).click();
  await expect(page.locator(".uni-page-head__title")).toHaveText("故障演练组");
});

test("无权限 404：显示不可访问态", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_LOCKED, "无权访问组");

  const panel = page.getByTestId("chat-no-permission");
  await expect(panel).toBeVisible();
  await expect(panel).toContainText("无法访问这个群聊");
  await expect(panel).toContainText("你已不在该群组，或群组已归档。");
  await expect(page.getByTestId("chat-composer")).toHaveCount(0);
  await shoot(page, "06-chat-no-permission");
});

test("只读：停用群 can_send=false，禁用输入并保留历史", async ({ page }) => {
  const state = createState();
  await prepare(page, state);
  await openRoom(page, GROUP_INACTIVE, "旧车队组");

  await expect(page.locator(".uni-page-head__title")).toHaveText("旧车队组");
  await expect(page.locator(".chat-header__badge")).toHaveText("只读");
  await expect(page.getByTestId("chat-readonly")).toBeVisible();
  await expect(page.getByTestId("chat-readonly")).toContainText("群组已停用");
  await expect(page.locator(".chat-composer--disabled")).toContainText(
    "群组已停用，暂不能发送消息。",
  );
  await expect(page.getByTestId("chat-composer")).toHaveCount(0);
  await expect(page.getByTestId("chat-send")).toHaveCount(0);
  await expect(page.locator(".chat-message")).toHaveCount(1);
  await expect(page.locator(".chat-message")).toContainText(
    "群组停用前的最后一条消息",
  );
  await shoot(page, "05-chat-readonly");
});

test("WebSocket：收到 message.created 后聊天列表实时更新", async ({ page }) => {
  const state = createState();
  const ws = await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");

  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await expect(page.locator(".chat-message")).toHaveCount(3);
  await expect.poll(() => ws.connections).toBe(1);
  // ready 帧到达后实时状态为 online，不显示断线横幅
  await expect(page.getByTestId("chat-offline-banner")).toHaveCount(0);

  const socket = ws.sockets[0]!;
  const latestToday = new Date();
  latestToday.setHours(23, 59, 0, 0);
  socket.send(
    JSON.stringify({
      type: "message.created",
      data: {
        message_id: "msg-ws-01",
        group_id: GROUP_JOINED,
        client_message_id: "client-msg-ws-01",
        sender_user_id: "fixture-user-wang",
        sender_name: "王五",
        message_type: "text",
        text: "实时推送：东门道闸已修复",
        image_url: null,
        moderation_status: "approved",
        created_at: latestToday.toISOString(),
      },
    }),
  );

  await expect(page.locator(".chat-message")).toHaveCount(4);
  const lastMessage = page.locator(".chat-message").last();
  await expect(lastMessage).toContainText("王五");
  await expect(lastMessage).toContainText("实时推送：东门道闸已修复");
  await shoot(page, "11-chat-ws-message");
});

test("断线横幅与重试：socket 断开后提示，重试恢复实时连接", async ({ page }) => {
  const state = createState();
  const ws = await prepare(page, state);
  await openRoom(page, GROUP_JOINED, "绿化养护组");

  await expect(page.locator(".uni-page-head__title")).toHaveText("绿化养护组");
  await expect.poll(() => ws.connections).toBe(1);
  await expect(page.getByTestId("chat-offline-banner")).toHaveCount(0);

  // 模拟服务端断开连接
  await ws.sockets[0]!.close({ code: 1011, reason: "mock-network-drop" });
  const banner = page.getByTestId("chat-offline-banner");
  await expect(banner).toBeVisible();
  await expect(banner).toContainText("连接已断开，正在重连…");
  await expect(banner.getByTestId("chat-reconnect")).toBeVisible();
  await shoot(page, "07-chat-offline");

  // 点击重试重新取票并建立新的 socket
  await banner.getByTestId("chat-reconnect").click();
  await expect.poll(() => ws.connections).toBeGreaterThan(1);
  await expect(page.getByTestId("chat-offline-banner")).toHaveCount(0);
  await expect.poll(() => state.wsTickets).toBeGreaterThan(1);
});
