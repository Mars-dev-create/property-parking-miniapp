import type {
  ManagedMember,
  MemberRole,
  MemberScopeType,
  MemberStatus,
  UpdateMemberInput,
} from "@/services/members";

export type MemberEditDraft = {
  roleCode: string;
  scopeType: MemberScopeType;
  buildingIds: string[];
  status: MemberStatus;
  reason: string;
};

export type MemberDraftValidation =
  | { ok: true; data: UpdateMemberInput }
  | { ok: false; message: string };

export function createMemberEditDraft(member: ManagedMember): MemberEditDraft {
  return {
    roleCode: member.role_code,
    scopeType: member.data_scope_type,
    buildingIds: [...member.building_ids],
    status: member.status,
    reason: "",
  };
}

export function validateMemberEdit(
  draft: MemberEditDraft,
  member: ManagedMember,
  roles: readonly MemberRole[],
  communityId: string | null,
): MemberDraftValidation {
  const role = roles.find((item) => item.code === draft.roleCode);
  if (!role || !role.assignable || role.code === "OWNER") {
    return { ok: false, message: "请选择可分配的成员角色" };
  }

  const reason = draft.reason.trim().replace(/\s+/g, " ");
  if (reason.length > 200) {
    return { ok: false, message: "调整原因不能超过 200 个字" };
  }

  if (draft.scopeType === "COMMUNITY_SET" && !communityId) {
    return { ok: false, message: "当前成员群组没有可用的小区范围" };
  }
  if (draft.scopeType === "BUILDING_SET") {
    const selected = [...new Set(draft.buildingIds)];
    if (!selected.length) {
      return { ok: false, message: "请至少选择一栋负责楼栋" };
    }
  }
  if (draft.scopeType === "SELF" && role.code !== "RESIDENT") {
    return { ok: false, message: "本人资产范围仅适用于业主角色" };
  }

  return {
    ok: true,
    data: {
      version: member.version,
      role_code: role.code,
      data_scope_type: draft.scopeType,
      community_ids:
        draft.scopeType === "COMMUNITY_SET" && communityId ? [communityId] : [],
      building_ids: draft.scopeType === "BUILDING_SET" ? [...new Set(draft.buildingIds)] : [],
      status: draft.status,
      reason,
    },
  };
}

export { memberStatusLabel } from "@/domain/members/status";

export function memberScopeLabel(scopeType: MemberScopeType): string {
  switch (scopeType) {
    case "TENANT_ALL":
      return "全部小区";
    case "COMMUNITY_SET":
      return "当前小区";
    case "BUILDING_SET":
      return "指定楼栋";
    case "TEAM_SET":
      return "群组资产";
    case "SELF":
      return "本人资产";
  }
}

/**
 * 权限码 → 中文名。与 backend/app/domains/authorization_matrix.py 的
 * PERMISSION_DEFINITIONS 一一对应，单测会比对两份清单，缺一个就失败。
 */
export const PERMISSION_LABELS: Record<string, string> = {
  "community.manage": "小区管理",
  "building.read": "楼栋查看",
  "building.write": "楼栋编辑",
  "room_feature.read": "户号特征查看",
  "room_feature.write": "户号特征编辑",
  "room_feature.statistics": "户号特征统计",
  "building.delete": "楼栋删除",
  "parking.read": "车位查看",
  "parking.write": "车位编辑",
  "parking.delete": "车位删除",
  "shop.read": "商铺查看",
  "shop.write": "商铺编辑",
  "shop.delete": "商铺删除",
  "statistics.read": "统计查看",
  "export.execute": "Excel 导出",
  "utility_fee.write": "水电费登记",
  "member.manage": "成员管理",
};

/** 可读写模块：把「楼栋查看 + 楼栋编辑」压成「楼栋查看编辑」。 */
const READ_WRITE_MODULES: readonly { key: string; label: string }[] = [
  { key: "building", label: "楼栋" },
  { key: "parking", label: "车位" },
  { key: "shop", label: "商铺" },
  { key: "room_feature", label: "户号特征" },
];

const STANDALONE_PERMISSIONS: readonly string[] = [
  "statistics.read",
  "export.execute",
  "utility_fee.write",
  "community.manage",
  "member.manage",
];

/**
 * 把角色权限码压成一句人话，例如经理 → 「楼栋/车位/商铺查看编辑 · 统计 · 水电费登记」。
 * 只读与可编辑分开表达，删类权限单列。
 */
export function permissionSummary(permissions: readonly string[]): string {
  const set = new Set(permissions);
  const editable: string[] = [];
  const readable: string[] = [];
  for (const module of READ_WRITE_MODULES) {
    if (set.has(`${module.key}.write`)) editable.push(module.label);
    else if (set.has(`${module.key}.read`)) readable.push(module.label);
  }
  const parts: string[] = [];
  if (editable.length) parts.push(`${editable.join("/")}查看编辑`);
  if (readable.length) parts.push(`${readable.join("/")}查看`);
  for (const code of STANDALONE_PERMISSIONS) {
    if (!set.has(code)) continue;
    const label = PERMISSION_LABELS[code] ?? code;
    parts.push(label.replace(/^Excel /, "").replace(/查看$/, ""));
  }
  const deletions = permissions
    .filter((code) => code.endsWith(".delete"))
    .map((code) => PERMISSION_LABELS[code] ?? code);
  parts.push(...deletions);
  return parts.join(" · ") || "无权限";
}

/**
 * 权限标签用的短名。与 PERMISSION_LABELS 同源，只是把长名压成 2–4 字，
 * 便于在一行里排 3 个标签而不换行。
 */
export const PERMISSION_TAG_LABELS: Record<string, string> = {
  "community.manage": "小区管理",
  "member.manage": "成员管理",
  "building.read": "楼栋查看",
  "building.write": "楼栋编辑",
  "building.delete": "楼栋删除",
  "parking.read": "车位查看",
  "parking.write": "车位编辑",
  "parking.delete": "车位删除",
  "shop.read": "商铺查看",
  "shop.write": "商铺编辑",
  "shop.delete": "商铺删除",
  "statistics.read": "统计",
  "export.execute": "数据导出",
  "utility_fee.write": "水电登记",
  "room_feature.read": "特征查看",
  "room_feature.write": "特征编辑",
  "room_feature.statistics": "特征统计",
};

/**
 * 标签优先级：按"风险从高到低"，让授权面最大的能力先露出来。
 * 不按接口返回顺序——那样负责人看到的会是三个"查看"。
 */
const PERMISSION_TAG_PRIORITY: readonly string[] = [
  "community.manage",
  "member.manage",
  "building.delete",
  "parking.delete",
  "shop.delete",
  "room_feature.write",
  "room_feature.statistics",
  "building.write",
  "parking.write",
  "shop.write",
  "export.execute",
  "utility_fee.write",
  "statistics.read",
  "room_feature.read",
  "building.read",
  "parking.read",
  "shop.read",
];

export type PermissionTags = {
  tags: string[];
  extra: number;
};

/** 取前 limit 个高优权限做标签，其余折叠成 extra。 */
export function permissionTags(
  permissions: readonly string[],
  limit = 3,
): PermissionTags {
  const granted = new Set(permissions);
  const ordered = [
    ...PERMISSION_TAG_PRIORITY.filter((code) => granted.has(code)),
    ...[...granted].filter((code) => !PERMISSION_TAG_PRIORITY.includes(code)).sort(),
  ];
  const tags = ordered
    .slice(0, limit)
    .map((code) => PERMISSION_TAG_LABELS[code] ?? PERMISSION_LABELS[code] ?? code);
  return { tags, extra: Math.max(0, ordered.length - limit) };
}
