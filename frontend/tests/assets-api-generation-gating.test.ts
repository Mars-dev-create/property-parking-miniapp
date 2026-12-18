import { describe, expect, it } from "vitest";

import type { RepositoryScope } from "@/domain/assets/types";
import type { ApiRequester } from "@/api/transport";
import { ApiAssetRepository } from "@/repositories/assets/api";

const scope: RepositoryScope = { tenantId: "tenant-1", communityId: "community-1" };

function createSend(responses: Record<string, unknown>) {
  const paths: string[] = [];
  const requests: Array<{ path: string; method?: string; data?: unknown }> = [];
  const send = (async (options: { path: string; method?: string; data?: unknown }) => {
    paths.push(options.path);
    const recorded: { path: string; method?: string; data?: unknown } = { path: options.path };
    if (options.method !== undefined) recorded.method = options.method;
    if (options.data !== undefined) recorded.data = options.data;
    requests.push(recorded);
    const data = responses[options.path];
    if (data === undefined) {
      throw new Error(`unexpected request path: ${options.path}`);
    }
    return { data, meta: { request_id: "req-test" } };
  }) as ApiRequester;
  return { paths, requests, send };
}

function listItem(id: string, status: "draft" | "active") {
  return {
    ledger_id: id,
    name: `车库-${id}`,
    generation_mode: "rules",
    total_spaces: 4,
    registered_spaces: status === "active" ? 2 : 0,
    occupied_spaces: status === "active" ? 1 : 0,
    vacant_spaces: 2,
    arrears_spaces: 0,
    status,
    version: 3,
  };
}

function detailDto(id: string, status: "draft" | "active") {
  return {
    ledger_id: id,
    tenant_id: "tenant-1",
    community_id: "community-1",
    name: `车库-${id}`,
    generation_mode: "rules",
    status,
    version: 3,
    total_spaces: 4,
    created_at: "2026-08-01T00:00:00+00:00",
    updated_at: "2026-08-01T00:00:00+00:00",
  };
}

function layoutDto(id: string, status: "draft" | "active") {
  return {
    ledger_id: id,
    name: `车库-${id}`,
    status,
    total_spaces: 4,
    filtered_count: 4,
    items: [
      { floor_label: "B1", zone_name: "A" },
      { floor_label: "B1", zone_name: "A" },
      { floor_label: "B1", zone_name: "A" },
      { floor_label: "B1", zone_name: "A" },
    ],
    next_cursor: null,
    has_more: false,
  };
}

function buildResponses() {
  return {
    "/parking-ledgers?page_size=50": {
      items: [listItem("ledger-active", "active"), listItem("ledger-draft", "draft")],
      next_cursor: null,
      has_more: false,
    },
    "/parking-ledgers/ledger-active": detailDto("ledger-active", "active"),
    "/parking-ledgers/ledger-draft": detailDto("ledger-draft", "draft"),
    "/parking-ledgers/ledger-active/layout?page_size=50": layoutDto("ledger-active", "active"),
    "/parking-ledgers/ledger-draft/layout?page_size=50": layoutDto("ledger-draft", "draft"),
  };
}

describe("ApiAssetRepository parking detail compatibility", () => {
  it("does not request removed generation data when listing ledgers", async () => {
    const { paths, send } = createSend(buildResponses());
    const repository = new ApiAssetRepository(scope, send);

    const ledgers = await repository.listParkingLedgers();

    expect(paths).toEqual([
      "/parking-ledgers?page_size=50",
      "/parking-ledgers/ledger-active",
      "/parking-ledgers/ledger-draft",
      "/parking-ledgers/ledger-active/layout?page_size=50",
      "/parking-ledgers/ledger-draft/layout?page_size=50",
    ]);
    expect(ledgers).toHaveLength(2);
  });

  it("resolves used ledgers from the current detail contract", async () => {
    const { paths, send } = createSend(buildResponses());
    const repository = new ApiAssetRepository(scope, send);

    const ledger = await repository.getParkingLedger("ledger-active");

    expect(paths).toEqual([
      "/parking-ledgers/ledger-active",
      "/parking-ledgers/ledger-active/layout?page_size=50",
    ]);
    expect(ledger.id).toBe("ledger-active");
    expect(ledger.floors).toEqual([{ floorNo: "B1", zones: [{ zoneCode: "A", count: 4 }] }]);
  });

  it("resolves draft-shaped legacy data without protection", async () => {
    const { paths, send } = createSend(buildResponses());
    const repository = new ApiAssetRepository(scope, send);

    await repository.getParkingLedger("ledger-draft");

    expect(paths).toEqual([
      "/parking-ledgers/ledger-draft",
      "/parking-ledgers/ledger-draft/layout?page_size=50",
    ]);
  });

  it("renames an existing ledger even when floors were not loaded", async () => {
    const { requests, send } = createSend(buildResponses());
    const repository = new ApiAssetRepository(scope, send);

    const saved = await repository.saveParkingLedger(
      {
        ledgerName: "地上",
        locationType: "ground",
        floors: [],
        numberingRule: { startNo: 1, padding: 3 },
        assetStatus: "active",
        version: 3,
      },
      "ledger-active",
    );

    expect(saved.ledgerName).toBe("车库-ledger-active");
    expect(requests).toEqual([
      { path: "/parking-ledgers/ledger-active" },
      { path: "/parking-ledgers/ledger-active/layout?page_size=50" },
      {
        path: "/parking-ledgers/ledger-active",
        method: "PATCH",
        data: { name: "地上", version: 3 },
      },
      { path: "/parking-ledgers/ledger-active" },
      { path: "/parking-ledgers/ledger-active/layout?page_size=50" },
    ]);
  });
});
