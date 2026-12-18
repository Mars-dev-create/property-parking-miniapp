<script setup lang="ts">
import { onLoad, onShow, onUnload } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppSelectField, {
  type AppSelectOption,
} from "@/components/base/AppSelectField.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import MemberBuildingSelector from "@/pages/profile/members/MemberBuildingSelector.vue";
import MemberGroupsSheet from "@/pages/profile/members/MemberGroupsSheet.vue";
import RoleTemplatesPanel from "@/components/profile/RoleTemplatesPanel.vue";
import {
  createMemberEditDraft,
  memberStatusLabel,
  permissionTags,
  type PermissionTags,
  validateMemberEdit,
  type MemberEditDraft,
} from "@/pages/profile/members/model";
import {
  getMemberMetadata,
  getMemberPermissions,
  listMembers,
  updateMember,
  updateMemberPermissions,
  type ManagedMember,
  type MemberMetadata,
  type MemberOverview,
} from "@/services/members";
import { getProfileAccessSummary } from "@/services/profile";
import {
  getRoleOverview,
  groupPermissions,
  permissionRiskLabel,
  type PermissionCatalogItem,
} from "@/services/roles";

type PageStatus = "loading" | "ready" | "error" | "no-permission";

useProtectedPage();

const status = ref<PageStatus>("loading");
const filterGroupId = ref("");
const filterGroupName = ref("");
const targetMembershipId = ref("");
const activeTab = ref<"members" | "roles">("members");
const canManageRoles = ref(false);
const overview = ref<MemberOverview | null>(null);
const memberSummary = ref<MemberMetadata | null>(null);
const errorMessage = ref("");
const editingMember = ref<ManagedMember | null>(null);
const savingMember = ref(false);
const operationError = ref("");
const versionConflict = ref(false);
const memberQuery = ref("");
const memberNextCursor = ref<string | null>(null);
const memberHasMore = ref(false);
const loadingMembers = ref(false);
let memberSearchTimer: ReturnType<typeof setTimeout> | null = null;
let memberLoadVersion = 0;
const MAX_RETAINED_MEMBERS = 200;
const draft = reactive<MemberEditDraft>({
  roleCode: "",
  scopeType: "COMMUNITY_SET",
  buildingIds: [],
  status: "active",
  reason: "",
});
const permissionCatalog = ref<PermissionCatalogItem[]>([]);
const permissionOverrides = ref<Record<string, boolean>>({});
const permissionRoleDefaults = ref<string[]>([]);
const permissionOpen = ref(false);
const permissionLoading = ref(false);
const permissionLoaded = ref(false);
const collapsedPermissionGroups = ref<Record<string, boolean>>({});
const lastRoleCode = ref("");
const permissionGroups = computed(() => groupPermissions(permissionCatalog.value));

const assignableRoles = computed(() =>
  (overview.value?.roles ?? []).filter((role) => role.assignable),
);
const roleOptions = computed<AppSelectOption[]>(() =>
  assignableRoles.value.map((role) => ({
    value: role.code,
    label: role.name,
  })),
);
const selectedRole = computed(() =>
  assignableRoles.value.find((role) => role.code === draft.roleCode),
);
const scopeOptions = computed<AppSelectOption[]>(() => [
  { value: "COMMUNITY_SET", label: "仅当前小区" },
  { value: "BUILDING_SET", label: "指定楼栋" },
  { value: "TEAM_SET", label: "所在群组资产" },
  ...(selectedRole.value?.code === "RESIDENT"
    ? [{ value: "SELF", label: "本人资产" }]
    : []),
  { value: "TENANT_ALL", label: "物业全部小区" },
]);
const statusOptions: readonly AppSelectOption[] = [
  { value: "active", label: "在职" },
  { value: "suspended", label: "停用账号" },
  { value: "removed", label: "移除成员" },
];
const memberCount = computed(
  () => memberSummary.value?.total_members ?? overview.value?.members.length ?? 0,
);
const activeInvitationCount = computed(
  () => memberSummary.value?.active_invitation_count ?? 0,
);
const unusedInvitationCount = computed(
  () => memberSummary.value?.unused_invitation_count ?? null,
);

const SCOPE_LABELS: Record<string, string> = {
  COMMUNITY_SET: "仅当前小区",
  BUILDING_SET: "指定楼栋",
  TEAM_SET: "所在群组资产",
  SELF: "本人资产",
  TENANT_ALL: "物业全部小区",
};

/** 角色对应的默认权限来自 /members/metadata 的角色表，不在这里另立口径。 */
const rolePermissions = computed<Record<string, string[]>>(() =>
  Object.fromEntries(
    (overview.value?.roles ?? []).map((role) => [role.code, role.permissions]),
  ),
);

/** 编辑弹层里当前选中角色的权限清单，按后端目录顺序展示。 */
const draftRolePermissions = computed<readonly string[]>(() => {
  const role = assignableRoles.value.find((item) => item.code === draft.roleCode);
  return role ? [...role.permissions] : [];
});

function memberInitial(member: { display_name: string }): string {
  return member.display_name?.trim().slice(0, 1) || "员";
}

function permissionTagsFor(
  permissions: readonly string[],
  limit = 3,
): PermissionTags {
  return permissionTags(permissions, limit);
}

function memberScopeLabel(member: ManagedMember): string {
  const base = SCOPE_LABELS[member.data_scope_type] ?? member.data_scope_type;
  if (member.data_scope_type === "BUILDING_SET" && member.building_ids.length) {
    return `${base} ${member.building_ids.length} 栋`;
  }
  return base;
}

type AggregatedMember = {
  user_id: string;
  display_name: string;
  memberships: ManagedMember[];
  primary: ManagedMember;
  status: "active" | "suspended" | "removed";
  is_self: boolean;
  is_owner: boolean;
  is_group_owner: boolean;
  effectivePermissions: string[];
  hasEditableMembership: boolean;
};

const groupSheetMember = ref<AggregatedMember | null>(null);
const editorFromGroupSheet = ref(false);
const expandedPermissionMembers = ref<Record<string, boolean>>({});
const groupSheetGroups = computed(() => groupSheetMember.value?.memberships ?? []);
const groupSheetEditableIds = computed(() =>
  (groupSheetMember.value?.memberships ?? [])
    .filter(canEditMembership)
    .map((membership) => membership.membership_id),
);

const aggregatedMembers = computed<AggregatedMember[]>(() => {
  const buckets = new Map<string, ManagedMember[]>();
  for (const member of overview.value?.members ?? []) {
    const current = buckets.get(member.user_id);
    if (current) current.push(member);
    else buckets.set(member.user_id, [member]);
  }
  return [...buckets.entries()].map(([userId, memberships]) => {
    const primary =
      memberships.find((member) => member.status === "active") ?? memberships[0]!;
    const status = memberships.some((member) => member.status === "active")
      ? "active"
      : memberships.some((member) => member.status === "suspended")
        ? "suspended"
        : "removed";
    // 停用/移除的群组成员关系不再代表当前权限，不能把历史权限并进标签。
    const activeMemberships = memberships.filter((member) => member.status === "active");
    const effectivePermissions = [
      ...new Set(
        activeMemberships.flatMap(
          (member) =>
            member.effective_permissions ??
            rolePermissions.value[member.role_code] ??
            [],
        ),
      ),
    ].sort();
    return {
      user_id: userId,
      display_name: primary.display_name,
      memberships,
      primary,
      status,
      is_self: memberships.some((member) => member.is_self),
      is_owner: memberships.some((member) => member.is_owner),
      is_group_owner: memberships.some((member) => member.is_group_owner === true),
      effectivePermissions,
      hasEditableMembership: memberships.some(
        (member) => !member.is_self && !member.is_owner && !member.is_group_owner,
      ),
    };
  });
});

function canEditMembership(member: ManagedMember): boolean {
  return !member.is_self && !member.is_owner && !member.is_group_owner;
}

function aggregateRoleLabel(member: AggregatedMember): string {
  return member.is_group_owner ? "群主" : member.primary.role_name;
}

function openAggregateEditor(member: AggregatedMember): void {
  const target = member.memberships.find(canEditMembership);
  if (target) void openMemberEditor(target);
}

function openMembershipEditor(member: ManagedMember): void {
  if (canEditMembership(member)) void openMemberEditor(member);
}

function openGroupSheet(member: AggregatedMember): void {
  if (!member.memberships.length) return;
  editorFromGroupSheet.value = false;
  groupSheetMember.value = member;
}

function closeGroupSheet(): void {
  editorFromGroupSheet.value = false;
  groupSheetMember.value = null;
}

function selectGroupFromSheet(group: ManagedMember): void {
  if (!canEditMembership(group)) {
    uni.showToast({ title: "暂无编辑权限", icon: "none" });
    return;
  }
  void openMemberEditor(group, { fromGroupSheet: true });
}

function isPermissionExpanded(userId: string): boolean {
  return expandedPermissionMembers.value[userId] === true;
}

function togglePermissionExpanded(userId: string): void {
  expandedPermissionMembers.value = isPermissionExpanded(userId)
    ? {}
    : { [userId]: true };
}

function memberPermissionTags(member: AggregatedMember): PermissionTags {
  return permissionTagsFor(
    member.effectivePermissions,
    isPermissionExpanded(member.user_id) ? 100 : 3,
  );
}

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function handleRoleTemplatesChanged() {
  void loadOverview();
}

function openTab(tab: "members" | "roles") {
  if (tab === "roles" && !canManageRoles.value) return;
  activeTab.value = tab;
}

function goToGroupsForInvite() {
  uni.navigateTo({ url: "/pages/profile/groups/index" });
}

async function loadOverview() {
  status.value = "loading";
  errorMessage.value = "";
  operationError.value = "";
  try {
    const [metadata, members, access] = await Promise.all([
      getMemberMetadata(),
      listMembers({
        page_size: 20,
        ...(filterGroupId.value ? { group_id: filterGroupId.value } : {}),
      }),
      getProfileAccessSummary().catch(() => null),
    ]);
    canManageRoles.value = access?.can_manage_roles ?? false;
    if (!canManageRoles.value && activeTab.value === "roles") {
      activeTab.value = "members";
    }
    const result: MemberOverview = {
      roles: metadata.roles,
      members: members.items,
    };
    overview.value = result;
    memberSummary.value = metadata;
    if (filterGroupId.value) {
      filterGroupName.value = members.items[0]?.group_name ?? filterGroupName.value;
    }
    if (targetMembershipId.value) {
      const targetId = targetMembershipId.value;
      targetMembershipId.value = "";
      let target = members.items.find(
        (member) => member.membership_id === targetId,
      );
      if (!target) {
        const targetPage = await listMembers({
          membership_id: targetId,
          page_size: 1,
        });
        target = targetPage.items[0];
      }
      if (target) {
        if (filterGroupId.value && !filterGroupName.value) {
          filterGroupName.value = target.group_name;
        }
        void openMemberEditor(target);
      }
    }
    memberNextCursor.value = members.next_cursor;
    memberHasMore.value = members.has_more;
    status.value = "ready";
  } catch (error) {
    overview.value = null;
    memberSummary.value = null;
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    errorMessage.value = readableError(error, "成员权限数据加载失败，请稍后重试");
  }
}

function clearGroupFilter() {
  filterGroupId.value = "";
  filterGroupName.value = "";
  targetMembershipId.value = "";
  void loadOverview();
}

type SearchInputEvent = { detail: { value: string } };

function handleMemberSearchInput(event: unknown) {
  memberQuery.value = (event as SearchInputEvent).detail.value;
  if (memberSearchTimer) clearTimeout(memberSearchTimer);
  memberSearchTimer = setTimeout(() => {
    void reloadMembers();
  }, 250);
}

async function reloadMembers() {
  if (!overview.value) return;
  const requestVersion = ++memberLoadVersion;
  loadingMembers.value = true;
  operationError.value = "";
  try {
    const page = await listMembers({
      page_size: 20,
      ...(memberQuery.value.trim() ? { query: memberQuery.value.trim() } : {}),
      // 搜索/刷新是同一份列表，群组筛选必须跟 loadOverview、加载更多保持一致。
      ...(filterGroupId.value ? { group_id: filterGroupId.value } : {}),
    });
    if (requestVersion !== memberLoadVersion || !overview.value) return;
    overview.value.members = page.items;
    memberNextCursor.value = page.next_cursor;
    memberHasMore.value = page.has_more;
  } catch (error) {
    if (requestVersion === memberLoadVersion) {
      operationError.value = readableError(error, "成员列表加载失败，请稍后重试");
    }
  } finally {
    if (requestVersion === memberLoadVersion) loadingMembers.value = false;
  }
}

async function loadMoreMembers() {
  if (
    !overview.value ||
    !memberHasMore.value ||
    !memberNextCursor.value ||
    loadingMembers.value
  ) return;
  loadingMembers.value = true;
  operationError.value = "";
  try {
    const page = await listMembers({
      cursor: memberNextCursor.value,
      page_size: 20,
      ...(memberQuery.value.trim() ? { query: memberQuery.value.trim() } : {}),
      ...(filterGroupId.value ? { group_id: filterGroupId.value } : {}),
    });
    overview.value.members = [...overview.value.members, ...page.items].slice(
      -MAX_RETAINED_MEMBERS,
    );
    memberNextCursor.value = page.next_cursor;
    memberHasMore.value = page.has_more;
  } catch (error) {
    operationError.value = readableError(error, "更多成员加载失败，请稍后重试");
  } finally {
    loadingMembers.value = false;
  }
}

const overrideCount = computed(() => Object.keys(permissionOverrides.value).length);
let editorRequestVersion = 0;

function effectivePermission(code: string): boolean {
  const defaults = permissionRoleDefaults.value ?? [];
  return permissionOverrides.value[code] ?? defaults.includes(code);
}

const effectivePermissionCount = computed(
  () => permissionCatalog.value.filter((item) => effectivePermission(item.code)).length,
);

function togglePermissionOverride(code: string) {
  const defaults = permissionRoleDefaults.value ?? [];
  const next = !effectivePermission(code);
  const roleDefault = defaults.includes(code);
  const nextOverrides = { ...permissionOverrides.value };
  if (next === roleDefault) {
    delete nextOverrides[code];
  } else {
    nextOverrides[code] = next;
  }
  permissionOverrides.value = nextOverrides;
}

function togglePermissionGroup(category: string): void {
  collapsedPermissionGroups.value = {
    ...collapsedPermissionGroups.value,
    [category]: !collapsedPermissionGroups.value[category],
  };
}

function isPermissionGroupCollapsed(category: string): boolean {
  return collapsedPermissionGroups.value[category] === true;
}

function groupEffectiveCount(items: readonly PermissionCatalogItem[]): number {
  return items.filter((item) => effectivePermission(item.code)).length;
}

async function openMemberEditor(
  member: ManagedMember,
  options: { fromGroupSheet?: boolean } = {},
) {
  if (member.is_self || member.is_owner || member.is_group_owner) return;
  editorFromGroupSheet.value = options.fromGroupSheet === true;
  const requestVersion = ++editorRequestVersion;
  editingMember.value = member;
  Object.assign(draft, createMemberEditDraft(member));
  versionConflict.value = false;
  operationError.value = "";
  permissionOpen.value = false;
  permissionOverrides.value = {};
  permissionRoleDefaults.value = rolePermissions.value[member.role_code] ?? [];
  collapsedPermissionGroups.value = {};
  lastRoleCode.value = member.role_code;
  permissionLoaded.value = false;
  permissionLoading.value = true;
  try {
    if (!permissionCatalog.value.length) {
      const roleOverview = await getRoleOverview();
      permissionCatalog.value = roleOverview.permissions;
    }
    const detail = await getMemberPermissions(member.membership_id);
    if (requestVersion !== editorRequestVersion) return;
    permissionOverrides.value = { ...(detail.overrides ?? {}) };
    permissionRoleDefaults.value = detail.role_permissions ?? [];
    permissionLoaded.value = true;
  } catch {
    // 权限目录或覆盖读取失败时，退回角色默认权限，不阻塞角色调整。
  } finally {
    permissionLoading.value = false;
  }
}

function applyRoleTemplate() {
  // 换角色等于换模板，自定义覆盖回到新角色的默认值。
  permissionRoleDefaults.value = rolePermissions.value[draft.roleCode] ?? [];
  permissionOverrides.value = {};
  lastRoleCode.value = draft.roleCode;
}

function handleRoleChange() {
  if (draft.scopeType === "SELF" && selectedRole.value?.code !== "RESIDENT") {
    draft.scopeType = "COMMUNITY_SET";
  }
  if (overrideCount.value === 0) {
    applyRoleTemplate();
    return;
  }
  uni.showModal({
    title: "更换角色模板",
    content: "更换后会清空当前单独设置的权限，是否继续？",
    confirmText: "继续更换",
    success(result) {
      if (result.confirm) {
        applyRoleTemplate();
      } else {
        draft.roleCode = lastRoleCode.value;
      }
    },
  });
}

async function reloadConflictMember() {
  const membershipId = editingMember.value?.membership_id;
  if (!membershipId) return;
  await reloadMembers();
  const latest = overview.value?.members.find((item) => item.membership_id === membershipId);
  if (latest) openMemberEditor(latest);
}

function closeMemberEditor() {
  if (savingMember.value) return;
  editorRequestVersion += 1;
  editingMember.value = null;
  operationError.value = "";
  if (!editorFromGroupSheet.value) {
    groupSheetMember.value = null;
  }
}

function editingCommunityId(): string | null {
  return editingMember.value?.community_id ?? null;
}

async function saveMember() {
  const member = editingMember.value;
  if (!member || savingMember.value) return;
  const result = validateMemberEdit(
    draft,
    member,
    assignableRoles.value,
    editingCommunityId(),
  );
  if (!result.ok) {
    operationError.value = result.message;
    return;
  }

  const isHighRisk =
    result.data.status !== member.status ||
    result.data.role_code !== member.role_code ||
    result.data.data_scope_type !== member.data_scope_type;
  if (isHighRisk) {
    const confirmation = await uni.showModal({
      title: "确认调整成员权限",
      content: "保存后该成员的当前物业会话会立即失效，需要重新登录。",
      confirmText: "确认保存",
    });
    if (!confirmation.confirm) return;
  }

  savingMember.value = true;
  operationError.value = "";
  try {
    const updated = await updateMember(member.membership_id, result.data);
    let resolvedVersion = updated.version;
    try {
      if (permissionLoaded.value || overrideCount.value > 0) {
        const permissions = await updateMemberPermissions(updated.membership_id, {
          version: updated.version,
          overrides: permissionOverrides.value,
        });
        resolvedVersion = permissions.version;
      }
    } catch (error) {
      throw new Error(
        `角色已更新，但自定义权限保存失败：${readableError(error, "请稍后重试")}`,
      );
    }
    if (overview.value) {
      overview.value.members = overview.value.members.map((item) =>
        item.membership_id === updated.membership_id
          ? { ...updated, version: resolvedVersion }
          : item,
      );
    }
    editingMember.value = null;
    editorFromGroupSheet.value = false;
    groupSheetMember.value = null;
    uni.showToast({ title: "成员权限已更新", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "成员权限更新失败，请稍后重试");
    versionConflict.value = error instanceof ApiClientError && error.code === "VERSION_CONFLICT";
  } finally {
    savingMember.value = false;
  }
}

onLoad((query) => {
  const params = (query ?? {}) as Record<string, string | undefined>;
  filterGroupId.value = params.group_id ?? "";
  targetMembershipId.value = params.membership_id ?? "";
});

onShow(() => {
  void loadOverview();
});

onUnload(() => {
  if (memberSearchTimer) clearTimeout(memberSearchTimer);
  memberLoadVersion += 1;
});
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    title=""
    :state="status === 'ready' ? null : status"
    :state-title="
      status === 'loading'
        ? '正在加载成员'
        : status === 'no-permission'
          ? '无权管理成员'
          : '成员数据加载失败'
    "
    :state-description="errorMessage"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadOverview"
  >
    <scroll-view class="members-scroll" scroll-y :show-scrollbar="false">
    <AppNotice
      v-if="operationError"
      class="member-notice"
      tone="error"
      title="操作未完成"
      :description="operationError"
    />
    <view v-if="versionConflict" class="member-conflict-action">
      <AppButton variant="secondary" @click="reloadConflictMember">
        刷新最新版本
      </AppButton>
    </view>

    <view v-if="filterGroupId" class="member-filter-banner" data-testid="member-group-filter">
      <text class="member-filter-banner__text">仅显示 {{ filterGroupName || "该群组" }} 的成员</text>
      <text class="member-filter-banner__clear" role="button" @click="clearGroupFilter">查看全部</text>
    </view>

    <view v-if="!filterGroupId" class="member-stats" data-testid="member-stats">
      <view class="member-stat">
        <text class="member-stat__value">{{ memberCount }}</text>
        <text class="member-stat__label">团队成员</text>
      </view>
      <view class="member-stat">
        <text class="member-stat__value">{{ activeInvitationCount }}</text>
        <text class="member-stat__label">有效邀请码</text>
      </view>
      <view class="member-stat">
        <text class="member-stat__value">{{ unusedInvitationCount ?? "—" }}</text>
        <text class="member-stat__label">未使用邀请码</text>
      </view>
    </view>

    <view
      v-if="!filterGroupId"
      class="member-invite-handoff"
      role="button"
      @click="goToGroupsForInvite"
    >
      <AppIcon name="users" tone="primary" :size="20" decorative />
      <text class="member-invite-handoff__text">邀请码在「我的群组」生成和管理</text>
      <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
    </view>

    <view v-if="!filterGroupId && canManageRoles" class="member-tabs" role="tablist">
      <button
        class="member-tab"
        :class="{ 'member-tab--active': activeTab === 'members' }"
        role="tab"
        :aria-selected="activeTab === 'members'"
        data-testid="member-tab-members"
        @click="openTab('members')"
      >成员管理</button>
      <button
        v-if="canManageRoles"
        class="member-tab"
        :class="{ 'member-tab--active': activeTab === 'roles' }"
        role="tab"
        :aria-selected="activeTab === 'roles'"
        data-testid="member-tab-roles"
        @click="openTab('roles')"
      >角色模板管理</button>
    </view>

    <template v-if="activeTab === 'members'">
    <view class="member-section">
      <view class="member-search">
        <AppIcon name="magnifying-glass" tone="muted" :size="18" decorative />
        <input
          class="member-search__input"
          :value="memberQuery"
          placeholder="搜索成员昵称、角色或群组"
          @input="handleMemberSearchInput"
        />
      </view>
      <text v-if="loadingMembers" class="member-search__status">正在更新成员列表…</text>

      <view class="member-list" data-testid="member-list">
        <article
          v-for="member in aggregatedMembers"
          :key="member.user_id"
          class="member-row"
          :class="{ 'member-row--current': member.is_self }"
        >
          <view
            class="member-row__main"
            :class="{ 'member-row__main--clickable': member.hasEditableMembership }"
            role="button"
            @click="openAggregateEditor(member)"
          >
            <view class="member-avatar" aria-hidden="true">
              <text class="member-avatar__initial">{{ memberInitial(member) }}</text>
            </view>
            <view class="member-row__identity">
              <view class="member-row__name-line">
                <text class="member-row__name">{{ member.display_name }}</text>
                <text v-if="member.is_self" class="member-row__self">当前账号</text>
                <text
                  v-if="member.status !== 'active'"
                  class="member-status member-status--danger"
                >{{ memberStatusLabel(member.status) }}</text>
              </view>
              <view class="member-row__sub">
                <text class="member-row__role">{{ aggregateRoleLabel(member) }}</text>
                <text class="member-row__sep">·</text>
                <text class="member-row__scope">{{ memberScopeLabel(member.primary) }}</text>
              </view>
            </view>
            <text
              v-if="!member.hasEditableMembership && !member.is_self"
              class="member-row__protected"
            >受保护</text>
            <AppIcon
              v-if="member.hasEditableMembership"
              name="arrow-right"
              tone="muted"
              :size="18"
              decorative
            />
          </view>

          <view class="member-row__meta">
            <button
              v-if="member.memberships.length"
              class="member-meta-action"
              :aria-label="`查看 ${member.display_name} 的所属群组`"
              @click.stop="openGroupSheet(member)"
            >
              <AppIcon name="users" tone="muted" :size="18" decorative />
              <text class="member-meta-action__label">所属群组</text>
              <text class="member-meta-action__count">{{ member.memberships.length }} 个</text>
              <AppIcon name="arrow-right" tone="muted" :size="16" decorative />
            </button>
            <text v-else class="member-meta-empty">暂未加入群组</text>
            <view
              v-if="member.memberships.length && member.effectivePermissions.length"
              class="member-meta-sep"
            />
            <button
              v-if="member.effectivePermissions.length"
              class="member-meta-action"
              :aria-expanded="isPermissionExpanded(member.user_id)"
              @click.stop="togglePermissionExpanded(member.user_id)"
            >
              <text class="member-meta-action__label">合并权限</text>
              <text class="member-meta-action__count">{{ member.effectivePermissions.length }} 项</text>
              <AppIcon
                :name="isPermissionExpanded(member.user_id) ? 'caret-down' : 'arrow-right'"
                tone="muted"
                :size="16"
                decorative
              />
            </button>
            <text v-else class="member-meta-empty">暂无权限</text>
          </view>

          <view
            v-if="isPermissionExpanded(member.user_id) && member.effectivePermissions.length"
            class="member-perms-panel"
            :data-testid="`member-perm-${member.primary.membership_id}`"
          >
            <view class="member-perms__tags">
              <text v-for="tag in memberPermissionTags(member).tags" :key="tag" class="member-perm-tag">
                {{ tag }}
              </text>
            </view>
            <button
              class="member-perms__collapse"
              @click.stop="togglePermissionExpanded(member.user_id)"
            >收起</button>
          </view>
        </article>
      </view>
      <text v-if="!loadingMembers && !aggregatedMembers.length" class="member-empty">
        {{
          filterGroupId
            ? "该群组还没有成员。"
            : memberQuery.trim()
              ? "没有找到匹配的成员，可调整搜索词。"
              : "当前小区还没有成员。"
        }}
      </text>
      <text v-if="memberHasMore" class="member-load-more" role="button" @click="loadMoreMembers">
        {{ loadingMembers ? "加载中…" : "加载更多成员" }}
      </text>
    </view>
    </template>

    <RoleTemplatesPanel
      v-else
      @changed="handleRoleTemplatesChanged"
    />

    </scroll-view>

    <MemberGroupsSheet
      :open="Boolean(groupSheetMember)"
      :groups="groupSheetGroups"
      :editable-ids="groupSheetEditableIds"
      @close="closeGroupSheet"
      @select="selectGroupFromSheet"
    />

    <view v-if="editingMember" class="member-editor-layer" data-testid="member-editor">
      <view class="member-editor-layer__backdrop" @click="closeMemberEditor" />
      <view class="member-editor-layer__panel">
        <view class="member-editor__header">
          <view>
            <text class="member-editor__title">调整 {{ editingMember.display_name }}</text>
            <text class="member-editor__description">
              {{ editingMember.group_name }} · 修改后会撤销该成员在当前物业的活跃会话。
            </text>
          </view>
          <button
            class="member-editor__close"
            :disabled="savingMember"
            aria-label="关闭成员编辑"
            @click="closeMemberEditor"
          >
            <AppIcon name="x-circle" tone="muted" :size="28" decorative />
          </button>
        </view>

        <scroll-view class="member-editor-layer__content" scroll-y :show-scrollbar="false">
          <view class="member-editor__form">
            <AppSelectField
              v-model="draft.roleCode"
              label="角色模板"
              :options="roleOptions"
              :disabled="savingMember"
              @change="handleRoleChange"
            />
            <text class="role-template-summary" data-testid="member-role-summary">
              角色模板：{{ selectedRole?.name ?? "未选择" }} · 默认 {{ draftRolePermissions.length }} 项权限
            </text>
            <AppSelectField
              v-model="draft.scopeType"
              label="数据范围"
              :options="scopeOptions"
              :disabled="savingMember"
            />
            <MemberBuildingSelector
              v-if="draft.scopeType === 'BUILDING_SET'"
              v-model:selected-ids="draft.buildingIds"
              :membership-id="editingMember.membership_id"
              :disabled="savingMember"
            />
            <AppNotice
              v-else-if="draft.scopeType === 'TEAM_SET'"
              tone="info"
              title="范围由群组配置决定"
              description="成员只使用所在群组已审核的楼栋、商铺和车位范围，不能在此手工提交资产 ID。"
            />
            <AppNotice
              v-else-if="draft.scopeType === 'SELF'"
              tone="info"
              title="本人资产由服务端识别"
              description="系统只读取已审核的主体与户号关系，不接受手工选择户号。"
            />
            <AppSelectField
              v-model="draft.status"
              label="成员状态"
              :options="statusOptions"
              :disabled="savingMember"
            />

            <button
              class="permission-toggle"
              :disabled="savingMember || permissionLoading"
              @click="permissionOpen = !permissionOpen"
            >
              <view class="permission-toggle__copy">
                <text class="permission-toggle__title">权限设置</text>
                <text class="permission-toggle__summary">
                  {{ permissionLoading ? "正在读取权限…" : `当前权限 ${effectivePermissionCount} 项` }}
                </text>
              </view>
              <text class="permission-toggle__action">{{ permissionOpen ? "收起" : "展开" }}</text>
            </button>
            <view v-if="permissionOpen && !permissionLoading" class="permission-groups">
              <template v-for="group in permissionGroups" :key="group.category">
              <view
                class="permission-group"
                :class="{ 'permission-group--collapsed': isPermissionGroupCollapsed(group.category) }"
              >
                <button
                  class="permission-group__head"
                  :aria-expanded="!isPermissionGroupCollapsed(group.category)"
                  :disabled="savingMember"
                  @click="togglePermissionGroup(group.category)"
                >
                  <text class="permission-group__title">{{ group.category }}</text>
                  <text class="permission-group__meta">{{ groupEffectiveCount(group.items) }} 项</text>
                  <AppIcon
                    class="permission-group__caret"
                    :class="{ 'permission-group__caret--open': !isPermissionGroupCollapsed(group.category) }"
                    name="caret-down"
                    tone="muted"
                    :size="20"
                    decorative
                  />
                </button>
                <view
                  v-for="permission in group.items"
                  :key="permission.code"
                  class="permission-row"
                  :class="{ 'permission-row--enabled': effectivePermission(permission.code) }"
                  role="checkbox"
                  :aria-checked="effectivePermission(permission.code)"
                  @click="togglePermissionOverride(permission.code)"
                >
                    <view
                      class="permission-check"
                      :class="{ 'permission-check--checked': effectivePermission(permission.code) }"
                    >
                      <AppIcon
                        v-if="effectivePermission(permission.code)"
                        name="check-circle"
                        tone="inverse"
                        :size="20"
                        decorative
                      />
                    </view>
                    <view class="permission-row__copy">
                      <view class="permission-row__heading">
                        <text class="permission-row__name">{{ permission.name }}</text>
                        <text
                          class="permission-row__risk"
                          :class="`permission-row__risk--${permission.risk_level}`"
                        >{{ permissionRiskLabel(permission.risk_level) }}</text>
                      </view>
                    </view>
                  </view>
                </view>
              </template>
            </view>

            <AppFormField
              v-model="draft.reason"
              label="调整原因（选填）"
              placeholder="例如：岗位调整，仅负责当前小区"
              :maxlength="200"
              :disabled="savingMember"
            />
          </view>
        </scroll-view>

        <view class="member-editor-layer__footer">
          <AppButton variant="secondary" :disabled="savingMember" @click="closeMemberEditor">
            取消
          </AppButton>
          <AppButton :loading="savingMember" @click="saveMember">
            保存调整
          </AppButton>
        </view>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.members-scroll {
  height: calc(100vh - 120rpx);
  height: calc(100vh - 120rpx - env(safe-area-inset-bottom));
}

.member-notice {
  margin-top: $spacing-2;
}

.member-conflict-action {
  margin-top: $spacing-1;
}

.member-search {
  display: flex;
  min-height: 44px;
  margin-top: $spacing-2;
  padding: 0 $spacing-1-5;
  align-items: center;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-input;
}

.member-search__input {
  min-width: 0;
  min-height: 44px;
  flex: 1;
  color: $color-text-primary;
  font-size: $font-small;
}

.member-search__status {
  display: block;
  margin-top: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-caption;
}

.member-load-more {
  display: flex;
  padding-top: $spacing-2;
  justify-content: center;
}

.member-filter-banner {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-1-5 $spacing-2;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  color: $color-text-secondary;
  font-size: $font-caption;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-control;
}

.member-filter-banner__text {
  min-width: 0;
  flex: 1;
}

.member-filter-banner__clear {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-weight: 700;
}

.member-stats {
  display: grid;
  margin-top: $spacing-2;
  padding: $spacing-2;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.member-stat {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: center;
  gap: 6rpx;
}

.member-stat__value {
  color: $color-text-primary;
  font-size: 40rpx;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.member-stat__label {
  color: $color-text-muted;
  font-size: $font-caption;
}

.member-invite-handoff {
  display: flex;
  min-height: $touch-min;
  margin-top: $spacing-1;
  padding: 0 $spacing-2;
  align-items: center;
  gap: $spacing-half;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.member-invite-handoff__text {
  min-width: 0;
  flex: 1;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 600;
}

.member-tabs {
  display: grid;
  margin-top: $spacing-2;
  padding: 6rpx;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  background: $color-surface-subtle;
  border-radius: $radius-pill;
}

.member-tab {
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-2;
  color: $color-text-muted;
  font-size: $font-small;
  font-weight: 700;
  background: transparent;
  border: 0;
  border-radius: $radius-pill;
}

.member-tab::after {
  border: 0;
}

.member-tab--active {
  color: $color-primary-text;
  background: $color-surface;
  box-shadow: 0 2rpx 8rpx rgba(53, 27, 22, 0.08);
}

.member-section {
  padding: $spacing-3 0;
  border-bottom: 2rpx solid $color-border;
}

.member-section__heading,
.member-editor__header {
  display: flex;
}

.member-section__heading,
.member-editor__header {
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.member-section__title,
.member-editor__title {
  display: block;
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
  line-height: 48rpx;
}

.member-section__description,
.member-editor__description {
  display: block;
  margin-top: $spacing-half;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

/* 段标题右侧只留数量，其余统计压成标题下的一行灰字（原来是三格统计卡，白占一屏） */
.member-section__meta { display: block; margin-top: 2rpx; color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.member-section__count { min-width: 48rpx; color: $color-text-muted; font-size: $font-small; font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; }

.member-editor__form {
  display: flex;
  margin-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
}

.member-avatar {
  display: flex;
  width: 76rpx;
  height: 76rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-md;
}

.member-avatar__initial {
  color: $color-primary-text;
  font-size: $font-body-large;
  font-weight: 800;
  line-height: 1;
}

/* 成员列表：一个容器承载多行，避免每人一张大卡 */
.member-list {
  overflow: hidden;
  margin-top: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
}

.member-row {
  padding: 16rpx $spacing-1-5;
  border-bottom: 1px solid $color-border-subtle;
}

.member-row:last-child {
  border-bottom: 0;
}

.member-row__main {
  display: flex;
  min-height: 88rpx;
  align-items: center;
  gap: 18rpx;
}

.member-row__main--clickable:active {
  opacity: 0.82;
}

.member-row__identity {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2rpx;
}

.member-row__name-line {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10rpx;
}

.member-row__name {
  min-width: 0;
  flex: 0 1 auto;
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 42rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.member-row__self {
  flex: 0 0 auto;
  padding: 2rpx 10rpx;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-primary-soft;
  border-radius: $radius-pill;
}

.member-row__sub {
  display: flex;
  min-width: 0;
  align-items: baseline;
  gap: 6rpx;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 34rpx;
}

.member-row__role {
  flex: 0 0 auto;
  color: $color-text-primary;
  font-weight: 700;
}

.member-row__sep {
  flex: 0 0 auto;
  color: $color-text-muted;
}

.member-row__scope {
  overflow: hidden;
  flex: 0 1 auto;
  color: $color-text-muted;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.member-row__protected {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: $font-caption;
}

.member-row__meta {
  display: flex;
  min-height: $touch-min;
  margin: 4rpx 0 0 94rpx;
  align-items: center;
  gap: 8rpx;
}

.member-meta-action {
  display: inline-flex;
  min-height: $touch-min;
  margin: 0;
  padding: 0 8rpx 0 0;
  align-items: center;
  gap: 6rpx;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
  line-height: 1;
  background: transparent;
  border: 0;
}

.member-meta-action::after {
  border: 0;
}

.member-meta-action__label {
  color: $color-text-muted;
  font-weight: 600;
}

.member-meta-action__count {
  color: $color-primary-text;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.member-meta-sep {
  width: 1px;
  height: 20rpx;
  margin: 0 2rpx;
  flex: 0 0 auto;
  background: $color-border-subtle;
}

.member-meta-empty {
  color: $color-text-muted;
  font-size: $font-caption;
}

.member-perms-panel {
  display: flex;
  margin: 0 0 4rpx 94rpx;
  padding: 8rpx 0 0;
  flex-direction: column;
  gap: 8rpx;
}

.member-perms__collapse {
  min-height: $touch-min;
  margin: 0;
  padding: 0 8rpx 0 0;
  align-self: flex-start;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 1;
  background: transparent;
  border: 0;
}

.member-perms__collapse::after {
  border: 0;
}

.member-perms__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8rpx;
}

.member-perm-tag {
  padding: 4rpx 12rpx;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 700;
  background: #fbf6f2;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-pill;
}

.member-status {
  padding: 2rpx $spacing-1;
  flex: 0 0 auto;
  color: $color-success;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-success-soft;
  border-radius: $radius-pill;
}

.member-status--danger {
  color: $color-error;
  background: $color-error-soft;
}


.member-empty {
  display: block;
  padding: $spacing-3 0;
  color: $color-text-secondary;
  font-size: $font-small;
  text-align: center;
}

.role-template-summary { display: block; color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }

.member-editor__close {
  display: flex;
  width: $touch-min;
  height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 0;
  border-radius: $radius-pill;
}

.member-editor__close::after {
  border: 0;
}

.member-editor__actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: $spacing-1;
}

@media (min-width: 900px) {
  .member-editor {
    right: $spacing-3;
    bottom: $spacing-3;
    left: auto;
    width: 720rpx;
    max-height: calc(100vh - 96rpx);
    max-height: calc(100dvh - 96rpx);
    border: 2rpx solid $color-border;
    border-radius: $radius-xl;
  }
}

/* 顶部统计条：借楼栋页的"标签 + 数值"形态，替代原来散在标题右侧的小灰字 */

.member-editor-layer {
  position: fixed;
  z-index: 990;
  inset: 0;
}

.member-editor-layer__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(35, 25, 22, 0.48);
}

.member-editor-layer__panel {
  position: absolute;
  right: 24rpx;
  bottom: calc(24rpx + constant(safe-area-inset-bottom));
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  left: 24rpx;
  display: flex;
  height: 88vh;
  height: 88dvh;
  max-height: 88vh;
  max-height: 88dvh;
  padding: 28rpx 26rpx 30rpx;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 30rpx;
  box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22);
}

.member-editor-layer__content {
  min-height: 0;
  margin-top: 16rpx;
  flex: 1 1 auto;
}

.member-editor-layer__footer {
  display: flex;
  flex: 0 0 auto;
  padding-top: 16rpx;
  justify-content: flex-end;
  gap: $spacing-1-5;
}

.member-editor-layer__footer :deep(.app-button) {
  flex: 1 1 0;
  min-width: 0;
}

.permission-toggle {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  text-align: left;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.permission-toggle::after {
  border: 0;
}

.permission-toggle__copy,
.permission-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.permission-toggle__title,
.permission-group__title {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
  line-height: 38rpx;
}

.permission-toggle__summary,
.permission-toggle__action {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}

.permission-toggle__action {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-weight: 700;
}

.permission-groups {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.permission-group {
  display: flex;
  flex-direction: column;
  gap: $spacing-1;
}

.permission-group__head {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  align-items: center;
  gap: $spacing-1;
  text-align: left;
  background: transparent;
  border: 0;
  border-bottom: 2rpx solid $color-border;
}

.permission-group__head::after {
  border: 0;
}

.permission-group__meta {
  margin-left: auto;
  color: $color-text-muted;
  font-size: $font-caption;
}

.permission-group__caret {
  flex: 0 0 auto;
  transition: transform 0.18s ease;
}

.permission-group__caret--open {
  transform: rotate(180deg);
}

.permission-group--collapsed .permission-row {
  display: none;
}

.permission-row {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1-5;
  text-align: left;
  background: transparent;
  border-bottom: 2rpx solid $color-border;
  border-radius: 0;
}

.permission-row--enabled {
  background: $color-primary-soft;
}

.permission-row__heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: $spacing-1;
}

.permission-row__name {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
  line-height: 36rpx;
}

.permission-row__risk {
  padding: 0 8rpx;
  font-size: 20rpx;
  line-height: 30rpx;
  border-radius: $radius-pill;
}

.permission-row__risk--high {
  color: $color-error;
  background: $color-error-soft;
}

.permission-row__risk--medium {
  color: $color-warning;
  background: $color-warning-soft;
}

.permission-row__risk--low {
  color: $color-text-muted;
  background: $color-surface-subtle;
}

.permission-check {
  display: flex;
  width: 40rpx;
  height: 40rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-text-inverse;
  background: $color-surface;
  border: 2rpx solid $color-border-strong;
  border-radius: 10rpx;
}

.permission-check--checked {
  background: $color-primary;
  border-color: $color-primary;
}

</style>
