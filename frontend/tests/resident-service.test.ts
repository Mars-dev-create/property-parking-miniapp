import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { getResidentDashboard } from "@/services/resident";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("resident service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({
      data: { subject_name: "林晓安" },
      meta: { request_id: "resident-service-test" },
    });
  });

  it("loads the server-owned current resident aggregate without client asset IDs", async () => {
    await expect(getResidentDashboard()).resolves.toEqual({ subject_name: "林晓安" });
    expect(request).toHaveBeenCalledWith({ path: "/resident/dashboard" });
  });
});
