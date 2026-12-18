import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { listAvailableScopes } from "@/services/scopes";
import { bootstrapWorkspace } from "@/services/workspaces";
import type { useScopeStore } from "@/stores/scope";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/services/scopes", () => ({ listAvailableScopes: vi.fn() }));

describe("workspaces service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(listAvailableScopes).mockResolvedValue([
      {
        tenant_id: "tenant-1",
        tenant_name: "安心物业",
        community_id: "community-1",
        community_name: "安心家园",
        community_timezone: "Asia/Shanghai",
        role_codes: ["OWNER"],
        permissions: ["building.write"],
      },
    ]);
  });

  it("submits workspace and first building as one bootstrap request", async () => {
    const data = {
      tenant_id: "tenant-1",
      community_id: "community-1",
      group_id: "group-1",
      membership_id: "membership-1",
      subscription_id: "subscription-1",
      trial_plan_code: "TRIAL",
      trial_starts_at: "2026-09-03T00:00:00Z",
      trial_ends_at: "2026-10-03T00:00:00Z",
      idempotency_replayed: false,
      building_id: "building-1",
      building_name: "1号楼",
      building_unit_count: 1,
      building_floor_count: 3,
      building_room_count: 12,
      building_special_floor_count: 0,
    };
    vi.mocked(request).mockResolvedValue({ data, meta: { request_id: "bootstrap-1" } });
    const setScope = vi.fn();
    const scopeStore = { setScope } as unknown as ReturnType<typeof useScopeStore>;
    const firstBuilding = {
      name: "1号楼",
      start_floor: 1,
      highest_floor: 3,
      default_rooms_per_floor: 4,
      numbering_style: "floor_dash_sequence" as const,
      skipped_floors: [],
      units: [{ unit_no: 1, name: "1单元" }],
      floor_overrides: [],
    };

    await expect(
      bootstrapWorkspace(
        { tenantName: "安心物业", communityName: "安心家园", firstBuilding },
        scopeStore,
      ),
    ).resolves.toEqual(data);
    expect(request).toHaveBeenCalledWith({
      path: "/tenants/bootstrap",
      method: "POST",
      data: {
        tenant_name: "安心物业",
        community_name: "安心家园",
        first_building: firstBuilding,
      },
    });
    expect(setScope).toHaveBeenCalledTimes(2);
  });
});
