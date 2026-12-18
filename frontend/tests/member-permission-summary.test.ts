import fs from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  PERMISSION_LABELS,
  permissionSummary,
  permissionTags,
} from "@/pages/profile/members/model";

/**
 * 权限码与中文名在前端要有一份展示映射；这份映射必须和后端权限目录一致，
 * 否则界面上会出现裸权限码或错名。这里直接读后端目录做比对。
 */
function readBackendPermissionCodes(): string[] {
  const file = path.resolve(
    process.cwd(),
    "../backend/app/domains/authorization_matrix.py",
  );
  const source = fs.readFileSync(file, "utf-8");
  const codes = [...source.matchAll(/PermissionDefinition\(\s*"([^"]+)"/g)].map(
    (match) => match[1]!,
  );
  return [...new Set(codes)];
}

describe("成员权限展示映射", () => {
  it("前端权限中文名与后端权限目录一一对应", () => {
    const backendCodes = readBackendPermissionCodes();
    expect(backendCodes.length).toBeGreaterThan(10);
    const missing = backendCodes.filter((code) => !(code in PERMISSION_LABELS));
    expect(missing, `缺少中文名：${missing.join(", ")}`).toEqual([]);
    const extra = Object.keys(PERMISSION_LABELS).filter(
      (code) => !backendCodes.includes(code),
    );
    expect(extra, `后端已不存在：${extra.join(", ")}`).toEqual([]);
  });

  it("权限摘要按原始需求表的口径拼句子", () => {
    // 需求表：经理 = 楼栋/车位/商铺查看编辑、统计、水电费登记
    expect(
      permissionSummary([
        "building.read",
        "building.write",
        "parking.read",
        "parking.write",
        "shop.read",
        "shop.write",
        "statistics.read",
        "utility_fee.write",
      ]),
    ).toBe("楼栋/车位/商铺查看编辑 · 统计 · 水电费登记");

    // 需求表：文员 = 楼栋编辑、车位/商铺查看、统计、水电费登记
    expect(
      permissionSummary([
        "building.read",
        "building.write",
        "parking.read",
        "shop.read",
        "statistics.read",
        "utility_fee.write",
      ]),
    ).toBe("楼栋查看编辑 · 车位/商铺查看 · 统计 · 水电费登记");

    // 需求表：保洁、保安 = 仅查看权限
    expect(
      permissionSummary(["building.read", "parking.read", "shop.read"]),
    ).toBe("楼栋/车位/商铺查看");

    // 需求表：会计 = 查看、统计、导出、水电费登记
    expect(
      permissionSummary([
        "building.read",
        "parking.read",
        "shop.read",
        "statistics.read",
        "export.execute",
        "utility_fee.write",
      ]),
    ).toBe("楼栋/车位/商铺查看 · 统计 · 导出 · 水电费登记");

    expect(permissionSummary([])).toBe("无权限");
  });

  it("删除类权限单列，不和查看编辑混在一起", () => {
    expect(
      permissionSummary(["building.read", "building.write", "building.delete"]),
    ).toBe("楼栋查看编辑 · 楼栋删除");
  });
});

describe("权限标签（成员卡用）", () => {
  it("按风险从高到低取前 N 个，其余折叠", () => {
    const result = permissionTags(
      [
        "building.read",
        "building.write",
        "parking.read",
        "parking.write",
        "shop.read",
        "shop.write",
        "statistics.read",
        "utility_fee.write",
      ],
      3,
    );
    // 经理：先露"编辑"类，而不是三个"查看"
    expect(result.tags).toEqual(["楼栋编辑", "车位编辑", "商铺编辑"]);
    expect(result.extra).toBe(5);
  });

  it("高风险管理权限优先于编辑类", () => {
    const result = permissionTags(
      ["building.read", "building.write", "member.manage", "community.manage"],
      3,
    );
    expect(result.tags).toEqual(["小区管理", "成员管理", "楼栋编辑"]);
    expect(result.extra).toBe(1);
  });

  it("权限少时不出现多余标签", () => {
    const result = permissionTags(["building.read", "parking.read", "shop.read"], 3);
    expect(result.tags).toEqual(["楼栋查看", "车位查看", "商铺查看"]);
    expect(result.extra).toBe(0);
  });

  it("删除类排在编辑类之前", () => {
    const result = permissionTags(["building.write", "building.delete"], 2);
    expect(result.tags).toEqual(["楼栋删除", "楼栋编辑"]);
  });
});
