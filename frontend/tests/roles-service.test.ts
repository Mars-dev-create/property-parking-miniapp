import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  createRole,
  deactivateRole,
  getRoleOverview,
  updateRole,
} from "@/services/roles";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("roles service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("loads the role overview", async () => {
    const overview = { permissions: [], system_roles: [], custom_roles: [] };
    vi.mocked(request).mockResolvedValue({
      data: overview,
      meta: { request_id: "request-roles" },
    });

    await expect(getRoleOverview()).resolves.toEqual(overview);
    expect(request).toHaveBeenCalledWith({ path: "/roles" });
  });

  it("uses governed role mutation routes", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { role_id: "role-1" },
      meta: { request_id: "request-role-mutation" },
    });
    const permissions = Object.fromEntries(
      Array.from({ length: 14 }, (_, index) => [`permission.${index}`, index === 0]),
    );

    await createRole({ name: "楼栋协管", permissions, reason: "创建岗位" });
    await updateRole("role-1", {
      expected_version: 1,
      name: "楼栋运营协管",
      permissions,
      reason: "调整职责",
    });
    await deactivateRole("role-1", { expected_version: 2, reason: "岗位停用" });

    expect(vi.mocked(request).mock.calls).toEqual([
      [{ path: "/roles", method: "POST", data: { name: "楼栋协管", permissions, reason: "创建岗位" } }],
      [{ path: "/roles/role-1", method: "PATCH", data: { expected_version: 1, name: "楼栋运营协管", permissions, reason: "调整职责" } }],
      [{ path: "/roles/role-1/actions/deactivate", method: "POST", data: { expected_version: 2, reason: "岗位停用" } }],
    ]);
  });
});
