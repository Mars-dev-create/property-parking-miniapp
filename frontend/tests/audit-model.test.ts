import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  auditActionLabel,
  auditFilterOptions,
  auditResourceLabel,
  auditSummaryText,
} from "@/pages/profile/audit/model";

describe("audit page model", () => {
  it("uses business labels and preserves unknown values", () => {
    expect(auditActionLabel("room.update")).toBe("编辑户号资料");
    expect(auditActionLabel("custom.action")).toBe("custom.action");
    expect(auditResourceLabel("room")).toBe("户号");
  });

  it("deduplicates filter options and formats safe summaries", () => {
    const base = {
      audit_id: "audit-1",
      action: "room.update",
      resource_type: "room",
      resource_id: "room-1",
      actor_user_id: "user-1",
      actor_display_name: "负责人",
      reason: null,
      request_id: "request-1",
      result: "succeeded" as const,
      created_at: "2026-08-13T00:00:00Z",
    };
    expect(auditFilterOptions([base, { ...base, audit_id: "audit-2" }])).toEqual({
      actions: ["room.update"],
      resources: ["room"],
      actors: [["user-1", "负责人"]],
    });
    expect(auditSummaryText({ version: 2, phone_number: "[已脱敏]" })).toContain(
      "phone_number: [已脱敏]",
    );
  });
});

describe("审计动作中文名与后端一致", () => {
  it("后端产生的业务动作都有中文名，不会显示裸英文码", () => {
    const backend = path.resolve(process.cwd(), "../backend/app");
    const actions = new Set<string>();
    const walk = (dir: string) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) {
          walk(full);
          continue;
        }
        if (!entry.name.endsWith(".py")) continue;
        const source = fs.readFileSync(full, "utf8");
        const matches = [
          ...source.matchAll(/action="([a-z_]+\.[a-z_.]+)"/g),
          ...source.matchAll(/[A-Z_]+\s*=\s*"([a-z_]+\.[a-z_.]+)"/g),
        ];
        for (const m of matches) {
          const action = m[1]!;
          // 跳过按请求来源拼接的内部动作（上传、限流、预检、IP 维度），
          // 它们不进业务操作记录；其余业务动作必须有中文名。
          if (
            action.startsWith("auth.") ||
            action.startsWith("rate_limit.") ||
            action.includes("upload") ||
            action.includes("preview") ||
            action.endsWith(".ip")
          ) {
            continue;
          }
          actions.add(action);
        }
      }
    };
    walk(backend);
    const business = [...actions];
    expect(business.length).toBeGreaterThan(30);
    const untranslated = business.filter((a) => auditActionLabel(a) === a);
    expect(untranslated, `缺中文名：${untranslated.slice(0, 8).join(", ")}`).toEqual([]);
  });
});
