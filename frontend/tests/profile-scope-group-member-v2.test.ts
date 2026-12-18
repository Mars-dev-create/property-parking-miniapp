import { describe, expect, it } from "vitest";

import scopesPage from "@/pages/onboarding/scopes/index.vue?raw";
import groupsPage from "@/pages/profile/groups/index.vue?raw";
import membersPage from "@/pages/profile/members/index.vue?raw";
import memberGroupsSheet from "@/pages/profile/members/MemberGroupsSheet.vue?raw";
import profilePage from "@/pages/profile/index.vue?raw";
import rolePanel from "@/components/profile/RoleTemplatesPanel.vue?raw";

describe("成员与权限：成员列表回到首屏", () => {
  it("成员页顶部是三列统计和成员/角色模板 tabs", () => {
    expect(membersPage).toContain('class="member-stats" data-testid="member-stats"');
    expect(membersPage).toContain('data-testid="member-tab-members"');
    expect(membersPage).toContain('data-testid="member-tab-roles"');
    expect(membersPage).toContain("角色模板管理");
    expect(membersPage).toContain("RoleTemplatesPanel");
    // 邀请码统一由群组页生成，成员页只保留只读统计和跳转。
    expect(membersPage).not.toContain("invite-existing");
    expect(membersPage).not.toContain('class="invite-layer"');
    expect(membersPage).not.toContain('data-testid="member-invite-open"');
    expect(membersPage).toContain("member-invite-handoff");
    expect(membersPage).toContain("邀请码在「我的群组」生成和管理");
  });

  it("三列统计显示团队成员、有效邀请码和未使用邀请码", () => {
    expect(membersPage).toContain("member-stat__value");
    expect(membersPage).toContain("团队成员");
    expect(membersPage).toContain("未使用邀请码");
    expect(membersPage).toContain("有效邀请码");
    expect(membersPage).toContain("memberCount");
    expect(membersPage).toContain("unusedInvitationCount");
    expect(membersPage).toContain("activeInvitationCount");
    expect(membersPage).not.toContain("待加入");
  });

  it("成员行第二行展示角色与数据范围，状态胶囊只给非在职成员", () => {
    expect(membersPage).toContain('class="member-row__role"');
    expect(membersPage).toContain('class="member-row__scope"');
    expect(membersPage).toMatch(/memberScopeLabel\(member\.primary\)/);
    expect(membersPage).toMatch(/v-if="member\.status !== 'active'"/);
  });

  it("成员为空或搜索无结果时给出明确空态", () => {
    expect(membersPage).toContain("没有找到匹配的成员，可调整搜索词。");
    expect(membersPage).toContain("当前小区还没有成员。");
    expect(membersPage).toContain("该群组还没有成员。");
    expect(membersPage).toContain("!loadingMembers && !aggregatedMembers.length");
  });

  it("成员按人聚合，群组和权限收进一行元信息", () => {
    expect(membersPage).toContain("aggregatedMembers");
    expect(membersPage).toContain("member-list");
    expect(membersPage).toContain("member-row__meta");
    expect(membersPage).toContain("MemberGroupsSheet");
    expect(memberGroupsSheet).toContain("member-groups-sheet");
    expect(memberGroupsSheet).toContain("70vh");
    expect(memberGroupsSheet).toContain("member-groups-sheet__row--readonly");
    expect(memberGroupsSheet).toContain("所属群组");
    expect(membersPage).toContain("暂无编辑权限");
    expect(membersPage).toContain("所属群组");
    expect(membersPage).toContain("暂未加入群组");
    expect(membersPage).toContain("permissionTagsFor");
    expect(membersPage).toContain("effective_permissions");
    expect(membersPage).toContain("total_members");
    // 停用/移除的群组关系不能继续贡献权限标签
    expect(membersPage).toContain("activeMemberships");
    expect(membersPage).toMatch(
      /activeMemberships[\s\S]{0,200}member\.status === "active"/,
    );
    // 默认只显示权限数量，展开后才渲染标签
    expect(membersPage).toContain("合并权限");
    expect(membersPage).toContain("member-meta-action");
    expect(membersPage).toContain("member-perms-panel");
    expect(membersPage).toContain("isPermissionExpanded");
    expect(membersPage).toContain("member-row__self");
    expect(membersPage).toContain("member-row__main--clickable");
    expect(membersPage).not.toContain("member-perms-hint");
  });

  it("成员编辑弹窗支持角色模板与当前权限勾选", () => {
    expect(membersPage).toContain('data-testid="member-editor"');
    expect(membersPage).toContain("permission-toggle");
    expect(membersPage).toContain("permission-groups");
    expect(membersPage).toContain("getMemberPermissions");
    expect(membersPage).toContain("updateMemberPermissions");
    expect(membersPage).toContain("togglePermissionOverride");
    expect(membersPage).toMatch(/roleOptions/);
    // 角色下拉 + 一行摘要，不再单独渲染角色权限预览块
    expect(membersPage).toContain('data-testid="member-role-summary"');
    expect(membersPage).not.toContain("role-permission-preview");
    // 只展示当前权限，不再显示模板来源、覆盖数和恢复模板
    expect(membersPage).toContain("当前权限");
    expect(membersPage).toContain("effectivePermissionCount");
    expect(membersPage).toContain("groupEffectiveCount");
    expect(membersPage).not.toContain("permissionState");
    expect(membersPage).not.toContain("恢复模板");
    expect(membersPage).not.toContain("项覆盖");
    expect(membersPage).toContain("permission-check");
    // 权限说明小字已从成员编辑器移除
    expect(membersPage).not.toContain("permission-row__description");
  });

  it("角色模板编辑器也不再显示权限说明小字", () => {
    expect(rolePanel).not.toContain("permission-row__description");
    expect(rolePanel).not.toContain("复制");
    expect(rolePanel).not.toContain("创建第一个角色");
    expect(rolePanel).toContain("openRole");
    expect(rolePanel).toContain("visiblePermissionGroups");
  });
});

describe("我的群组：统计与筛选收拢", () => {
  it("统计卡换成段标题下的一行灰字", () => {
    expect(groupsPage).not.toContain("group-stats__item");
    expect(groupsPage).not.toContain('class="group-stats"');
    expect(groupsPage).toMatch(/class="section-meta" data-testid="group-stats"/);
    expect(groupsPage).toContain("total_groups");
    expect(groupsPage).toContain("active_group_count");
    // 普通成员没有管理概览时不能显示“本小区共 0 个群组”
    expect(groupsPage).toContain("groupStatsText");
    expect(groupsPage).toMatch(/groupStatsText[\s\S]{0,500}已加入/);
  });

  it("移交群主候选按人去重", () => {
    expect(groupsPage).toContain("seenUserIds");
  });

  it("群组行展示成员数、当前邀请码、到期与使用次数", () => {
    expect(groupsPage).toMatch(/group-row__meta[\s\S]{0,160}active_member_count/);
    expect(groupsPage).toMatch(/group-row__meta[\s\S]{0,200}invite_code/);
    expect(groupsPage).toContain("group-row__invite-meta");
    expect(groupsPage).toContain("invite_code_expires_at");
    expect(groupsPage).toContain("inviteUsageLabel");
    expect(groupsPage).not.toContain("group-row__arrow");
    expect(groupsPage).not.toContain("group-tags");
  });

  it("状态胶囊只在负责人组或非启用状态出现", () => {
    expect(groupsPage).toMatch(/v-if="group\.is_owner_group \|\| group\.status !== 'active'"/);
  });

  it("筛选收成一行：搜索框内嵌「筛选 · 当前状态」", () => {
    expect(groupsPage).toContain("group-filter-row");
    expect(groupsPage).toContain("group-status-filter");
    expect(groupsPage).toContain("openGroupStatusFilter");
    // 独立的状态选择与清除/应用按钮已删除
    expect(groupsPage).not.toContain("group-filters__row");
    expect(groupsPage).not.toContain("group-filters__actions");
    expect(groupsPage).not.toContain("应用筛选");
  });

  it("主操作收进底部动作条，不再占页面顶部", () => {
    expect(groupsPage).toContain("AppPageActionBar");
    expect(groupsPage).toMatch(/data-testid="group-join-entry"[\s\S]{0,400}data-testid="group-create-entry"/);
    expect(groupsPage).not.toContain("group-quick-actions");
  });

  it("空态与「暂无商铺」同款白卡：动作进卡内，底部动作条不再重复", () => {
    expect(groupsPage).toMatch(/<AppStatePanel[\s\S]{0,400}data-testid="group-empty"/);
    expect(groupsPage).toMatch(/data-testid="group-empty"[\s\S]{0,400}kind="empty"/);
    expect(groupsPage).toMatch(/data-testid="group-empty"[\s\S]{0,600}:hide-icon="true"/);
    expect(groupsPage).toMatch(/:action-label="canManage \? '新建群组' : '用邀请码加入'"/);
    expect(groupsPage).toMatch(/:secondary-action-label="canManage \? '用邀请码加入' : ''"/);
    // 空态时隐藏底部动作条，同一动作只出现一次
    expect(groupsPage).toContain('v-if="hasAnyGroup || joinOpen"');
    expect(groupsPage).toMatch(/<template v-if="hasAnyGroup">[\s\S]{0,400}data-testid="group-join-entry"/);
  });

  it("新建群组改用底部弹窗，不再占用页面正文", () => {
    expect(groupsPage).toContain('data-testid="group-create-sheet"');
    expect(groupsPage).toContain("group-create-sheet__backdrop");
    expect(groupsPage).toContain("group-create-sheet__panel");
    expect(groupsPage).toContain("group-create-sheet__footer");
    expect(groupsPage).toContain("closeCreate");
    expect(groupsPage).not.toContain('class="create-form"');
  });

  it("我加入的群组卡片点行进群聊，齿轮仍打开成员视图", () => {
    expect(groupsPage).toMatch(
      /class="membership-row[^"]*"[\s\S]{0,400}@click="openChat\(membership\.group_id, groupDisplayName\(membership\)\)"/,
    );
    expect(groupsPage).toMatch(
      /data-testid="joined-group-membership"[\s\S]{0,300}@click\.stop="openMembership\(membership\)"/,
    );
    expect(groupsPage).toContain("function openMembership");
    expect(groupsPage).not.toMatch(/async function openMembership/);
    expect(groupsPage).toMatch(
      /function openMembership[\s\S]{0,300}editingMemberGroup\.value = membership/,
    );
    expect(groupsPage).not.toMatch(
      /function openMembership[\s\S]{0,300}openEditor\(group\)/,
    );
    expect(groupsPage).not.toContain("仅物业负责人可以查看群组配置");
    // 加入区卡片和弹窗必须使用同一个邀请码兜底，避免卡片有码、弹窗“未生成”
    expect(groupsPage).toMatch(
      /invite_code: membershipInviteCode\(editingMemberGroup\.value\) \|\| null/,
    );
  });

  it("我管理的群组与我加入的群组共用同一套卡片容器和行样式", () => {
    expect(groupsPage).toMatch(/\.membership-list,\s*\n\.group-list \{/);
    expect(groupsPage).toMatch(/\.membership-row,\s*\n\.group-row \{/);
    expect(groupsPage).toContain('class="group-row__icon"');
    expect(groupsPage).toMatch(/class="group-row group-row--clickable"/);
  });

  it("配置群组使用概览、邀请码、成员和更多操作白卡", () => {
    expect(groupsPage).toContain('data-testid="group-editor"');
    expect(groupsPage).toContain("group-editor-sheet");
    expect(groupsPage).toContain('data-testid="group-editor-overview"');
    expect(groupsPage).toContain("group-editor-card");
    expect(groupsPage).toContain("group-overview");
    expect(groupsPage).toContain('data-testid="group-editor-invite"');
    expect(groupsPage).toContain("group-invite-card__code");
    expect(groupsPage).toContain('data-testid="group-editor-transfer"');
    expect(groupsPage).toContain('data-testid="group-editor-leave"');
    // 移交只看群主身份，不依赖成员记录；退出才依赖成员记录
    expect(groupsPage).toMatch(
      /v-if="!isOwnerGroupManagement && \(\(editingGroup\.can_manage && editingGroup\.is_group_owner\) \|\| editingMembership\)"/,
    );
    expect(groupsPage).toMatch(
      /v-if="editingGroup\.can_manage && editingGroup\.is_group_owner"[\s\S]{0,200}group-editor-transfer/,
    );
    expect(groupsPage).toMatch(
      /v-if="editingMembership"[\s\S]{0,200}group-editor-leave/,
    );
    expect(groupsPage).toContain('data-testid="group-editor-toggle-status"');
    expect(groupsPage).toContain('data-testid="group-editor-delete"');
    expect(groupsPage).toContain("group-more-actions-card");
    expect(groupsPage).not.toContain("group-danger-card");
    expect(groupsPage).toContain("更多操作");
    expect(groupsPage).not.toContain("危险操作");
    expect(groupsPage).not.toContain("分享给同事加入");
    expect(groupsPage).not.toContain("editor-action__hint");
    expect(groupsPage).toContain('aria-label="复制邀请码"');
    expect(groupsPage).toContain('name="copy" tone="warning"');
    expect(groupsPage).toContain("rgba(255, 140, 0, 0.1)");
    expect(groupsPage).not.toContain("group-editor-save");
    expect(groupsPage).not.toMatch(/v-model="draft\./);
    expect(groupsPage).not.toContain("邀请默认角色");
    expect(groupsPage).not.toContain("默认有效期");
    expect(groupsPage).not.toContain("默认使用次数");
    expect(groupsPage).not.toContain("高级资产范围");
    expect(groupsPage).not.toContain("调整原因");
    expect(groupsPage).not.toMatch(/<section v-if="editingGroup"/);
  });

  it("负责人组加入区有管理入口，且管理弹窗不显示移交/退出", () => {
    expect(groupsPage).toContain("canManageOwnerGroup");
    expect(groupsPage).toContain('data-testid="owner-group-manage"');
    expect(groupsPage).toContain("openOwnerGroupManagement");
    expect(groupsPage).toContain("isTenantOwner");
    expect(groupsPage).toContain("!isOwnerGroupManagement");
  });

  it("群组配置成员区只预览前三人，可查看全部", () => {
    expect(groupsPage).toContain('data-testid="group-members"');
    expect(groupsPage).toContain("groupMembersPreview");
    expect(groupsPage).toContain("canViewAllGroupMembers");
    expect(groupsPage).toContain("查看全部");
    expect(groupsPage).toContain("openGroupMembers");
    expect(groupsPage).toContain("loadGroupMembers");
    expect(groupsPage).toContain("openGroupMemberEditor");
    expect(groupsPage).toContain(
      "group_id=${encodeURIComponent(member.group_id)}",
    );
  });

  it("群组创建、停用和删除原因都允许留空", () => {
    expect(groupsPage).toContain("创建原因（选填）");
    expect(groupsPage).toContain("原因（选填）");
    expect(groupsPage).not.toMatch(/reason\.length < 2/);
  });

  it("没有可管理的群组时不渲染「我管理的群组」空壳", () => {
    expect(groupsPage).toMatch(/v-if="canManage && managedGroups\.length"/);
  });

  it("管理群组只在「我管理的群组」展示，加入区只留未管理群组", () => {
    expect(groupsPage).toContain("managedGroupIds");
    expect(groupsPage).toMatch(
      /joinedOnlyGroups = computed\(\(\) =>[\s\S]{0,300}managedGroupIds\.value\.has\(membership\.group_id\)/,
    );
    // 管理区按小区分组渲染，每块一个小区标题
    expect(groupsPage).toMatch(/v-for="section in managedGroupSections"/);
    expect(groupsPage).toMatch(/v-for="group in section\.groups"/);
    expect(groupsPage).toMatch(/v-for="membership in joinedOnlyGroups"/);
    expect(groupsPage).not.toContain("joinedGroupIds");
  });

  it("群组按小区分开：分组标题与计数可见，跨小区组排最后", () => {
    expect(groupsPage).toContain("managedGroupSections");
    expect(groupsPage).toContain("跨小区协作组");
    expect(groupsPage).toMatch(/group-community__title/);
    expect(groupsPage).toMatch(/group-community__count/);
    // 新建群组显式带当前小区，避免落到别的社区
    expect(groupsPage).toMatch(/createGroup\(name, reason, scopeStore\.communityId/);
  });

  it("群组卡直接展示当前唯一邀请码，不再显示数量标签", () => {
    expect(groupsPage).toContain("invite_code_expires_at");
    expect(groupsPage).toContain("inviteUsageLabel");
    expect(groupsPage).not.toContain("groupCapabilityTags");
    expect(groupsPage).not.toContain("group-tags");
    expect(groupsPage).not.toContain("个邀请码");
  });

  it("建群成功展示六位邀请码，不在创建后直接打开配置", () => {
    expect(groupsPage).toContain('data-testid="group-invite-result"');
    expect(groupsPage).toContain("createdInvite");
    expect(groupsPage).toMatch(/created\.invite_code/);
    expect(groupsPage).toMatch(/createdInvite\.value = \{[\s\S]{0,160}code:/);
    expect(groupsPage).not.toMatch(/await loadManagedOverview\(\);\s*openEditor\(created\)/);
  });

  it("已有群组在卡片和配置弹窗展示当前唯一邀请码", () => {
    expect(groupsPage).toContain("inviteCodeByGroupId");
    expect(groupsPage).toContain("membershipInviteCode(membership)");
    expect(groupsPage).toContain('data-testid="group-editor-invite"');
    expect(groupsPage).toContain("regenerateGroupInviteCode");
    expect(groupsPage).toContain("revokeGroupInviteCode");
    expect(groupsPage).toContain("invite_code_used_count");
    expect(groupsPage).toContain("invite_code_max_uses");
    expect(groupsPage).toContain("旧邀请码会立即失效");
  });

  it("群主可移交，成员可退出群组", () => {
    expect(groupsPage).toContain("leaveGroup");
    expect(groupsPage).toContain("transferGroupOwner");
    expect(groupsPage).toContain("handleLeave");
    expect(groupsPage).toContain("handleTransfer");
    expect(groupsPage).toMatch(
      /listMembers\(\{\s*group_id: group\.group_id,\s*page_size: 50,?\s*\}\)/,
    );
  });
});

describe("选择小区：按参考图重做", () => {
  it("页内不再重复导航栏标题", () => {
    expect(scopesPage).not.toContain("选择当前工作小区");
    expect(scopesPage).toContain('class="page-nav-header__title">选择小区');
  });

  it("当前工作小区独立成块，列表平铺不再按组织分组", () => {
    expect(scopesPage).toContain('data-testid="scope-current-card"');
    expect(scopesPage).toContain("current-card__badge");
    expect(scopesPage).toContain("我的小区（");
    // 分组列表已删除
    expect(scopesPage).not.toContain("tenant-heading");
    expect(scopesPage).not.toContain("tenant-list");
  });

  it("筛选只保留「全部」和「我的负责」", () => {
    expect(scopesPage).toContain('data-testid="scope-filter-all"');
    expect(scopesPage).toContain('data-testid="scope-filter-owner"');
    expect(scopesPage).not.toContain("有权限</button>");
    expect(scopesPage).not.toContain("附近</button>");
    // 入口里的「有权限」是标签，不是筛选键
    expect(scopesPage).toMatch(/scopeFilter\.value === "owner"/);
  });

  it("行内带状态、楼栋数与缩略图，新增是右下角悬浮键", () => {
    expect(scopesPage).toContain("STATUS_LABELS");
    expect(scopesPage).toContain("buildingCount");
    expect(scopesPage).toContain("downloadCommunityLogo");
    expect(scopesPage).toContain('data-testid="scope-create-fab"');
    expect(scopesPage).not.toContain("AppPageActionBar");
  });

  it("重名小区补组织名，避免同名分不清", () => {
    expect(scopesPage).toContain("duplicatedNames");
    expect(scopesPage).toMatch(/duplicatedNames\.value\.has\(row\.name\)/);
  });
});

describe("头像上传幂等", () => {
  it("打开选图器之前就上锁，连点只处理一次", () => {
    expect(profilePage).toMatch(
      /uploadingAvatar\.value = true;[\s\S]{0,200}chooseSingleImage/,
    );
    expect(profilePage).toMatch(
      /chooseSingleImage[\s\S]{0,600}finally \{[\s\S]{0,80}uploadingAvatar\.value = false/,
    );
  });
});

describe("群组邀请码文案", () => {
  it("未生成时是生成入口，有码后才是重新生成", () => {
    expect(groupsPage).toContain(
      '{{ editingGroup.invite_code ? "重新生成" : "生成邀请码" }}',
    );
    expect(groupsPage).toContain(
      'title: hasCode ? "重新生成邀请码" : "生成邀请码"',
    );
    expect(groupsPage).toContain('? "旧邀请码会立即失效，已加入的成员不受影响。"');
    expect(groupsPage).toContain(
      'title: hasCode ? "邀请码已更新" : "邀请码已生成"',
    );
  });
});
