import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { getAuditLog, listAuditLogs } from "@/services/audit";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("audit service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: { items: [], next_cursor: null, has_more: false },
      meta: { request_id: "audit-service" },
    });
  });

  it("encodes scoped audit filters", async () => {
    await listAuditLogs({
      action: "room.update",
      actor_user_id: "actor one",
      resource_type: "room",
      cursor: "audit-next",
      page_size: 50,
    });

    expect(request).toHaveBeenCalledWith({
      path:
        "/audit-logs?action=room.update&actor_user_id=actor%20one&resource_type=room&cursor=audit-next&page_size=50",
    });
  });

  it("loads one audit detail through an encoded id", async () => {
    await getAuditLog("audit/id");
    expect(request).toHaveBeenCalledWith({ path: "/audit-logs/audit%2Fid" });
  });
});
