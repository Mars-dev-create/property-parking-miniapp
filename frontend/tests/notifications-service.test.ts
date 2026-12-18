import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  getNotificationUnreadCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "@/services/notifications";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("notifications service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: {},
      meta: { request_id: "notifications-service-test" },
    });
  });

  it("uses paginated filters and unread count contracts", async () => {
    await listNotifications("notification-next", 10, "payment");
    await listNotifications();
    await getNotificationUnreadCount("team");
    await getNotificationUnreadCount();

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/notifications?cursor=notification-next&page_size=10&type=payment" },
      { path: "/notifications?page_size=20" },
      { path: "/notifications/unread-count?type=team" },
      { path: "/notifications/unread-count" },
    ]);
  });

  it("encodes IDs and keeps single and bulk read mutations explicit", async () => {
    await markNotificationRead("message id");
    await markAllNotificationsRead("system");
    await markAllNotificationsRead();

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      {
        path: "/notifications/message%20id/read",
        method: "POST",
      },
      {
        path: "/notifications/read-all?type=system",
        method: "POST",
      },
      {
        path: "/notifications/read-all",
        method: "POST",
      },
    ]);
  });
});
