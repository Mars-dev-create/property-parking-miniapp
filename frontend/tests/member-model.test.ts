import { describe, expect, it } from "vitest";

import {
  createMemberEditDraft,
  validateMemberEdit,
} from "@/pages/profile/members/model";
import type { ManagedMember, MemberRole } from "@/services/members";

const member: ManagedMember = {
  membership_id: "membership-1",
  group_id: "group-1",
  group_name: "晨光花园物业组",
  community_id: "community-1",
  user_id: "user-1",
  display_name: "成员 user-1",
  role_code: "PROPERTY_MANAGER",
  role_name: "物业管理员",
  data_scope_type: "COMMUNITY_SET",
  community_ids: ["community-1"],
  building_ids: [],
  status: "active",
  joined_at: "2026-08-11T08:00:00Z",
  left_at: null,
  version: 3,
  is_self: false,
  is_owner: false,
};

const roles: MemberRole[] = [
  {
    code: "OWNER",
    name: "负责人",
    permissions: ["member.manage"],
    assignable: false,
  },
  {
    code: "ACCOUNTANT",
    name: "财务",
    permissions: ["billing.write"],
    assignable: true,
  },
];

describe("member management model", () => {
  it("creates an editor draft from the server member", () => {
    expect(createMemberEditDraft(member)).toEqual({
      roleCode: "PROPERTY_MANAGER",
      scopeType: "COMMUNITY_SET",
      buildingIds: [],
      status: "active",
      reason: "",
    });
  });

  it("builds a current-community update with a normalized reason", () => {
    expect(
      validateMemberEdit(
        {
          roleCode: "ACCOUNTANT",
          scopeType: "COMMUNITY_SET",
          buildingIds: [],
          status: "suspended",
          reason: "  岗位   调整  ",
        },
        member,
        roles,
        "community-1",
      ),
    ).toEqual({
      ok: true,
      data: {
        version: 3,
        role_code: "ACCOUNTANT",
        data_scope_type: "COMMUNITY_SET",
        community_ids: ["community-1"],
        building_ids: [],
        status: "suspended",
        reason: "岗位 调整",
      },
    });
  });

  it("rejects protected roles and missing community scope, allows empty reason", () => {
    expect(
      validateMemberEdit(
        {
          roleCode: "OWNER",
          scopeType: "TENANT_ALL",
          buildingIds: [],
          status: "active",
          reason: "角色调整",
        },
        member,
        roles,
        null,
      ),
    ).toMatchObject({ ok: false });
    expect(
      validateMemberEdit(
        {
          roleCode: "ACCOUNTANT",
          scopeType: "TENANT_ALL",
          buildingIds: [],
          status: "active",
          reason: " ",
        },
        member,
        roles,
        null,
      ),
    ).toMatchObject({ ok: true });
    expect(
      validateMemberEdit(
        {
          roleCode: "ACCOUNTANT",
          scopeType: "COMMUNITY_SET",
          buildingIds: [],
          status: "active",
          reason: "范围调整",
        },
        member,
        roles,
        null,
      ),
    ).toMatchObject({ ok: false });
  });

  it("validates building sets and resident self scope", () => {
    expect(
      validateMemberEdit(
        {
          roleCode: "ACCOUNTANT",
          scopeType: "BUILDING_SET",
          buildingIds: ["building-1", "building-1"],
          status: "active",
          reason: "限定负责楼栋",
        },
        member,
        roles,
        "community-1",
      ),
    ).toMatchObject({
      ok: true,
      data: { building_ids: ["building-1"], community_ids: [] },
    });
    expect(
      validateMemberEdit(
        {
          roleCode: "ACCOUNTANT",
          scopeType: "SELF",
          buildingIds: [],
          status: "active",
          reason: "尝试本人范围",
        },
        member,
        roles,
        "community-1",
      ),
    ).toMatchObject({ ok: false });
  });

});
