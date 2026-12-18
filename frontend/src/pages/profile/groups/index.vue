<script setup lang="ts">
import { onShow, onUnload } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import { showOperationError } from "@/utils/feedback";
import AppPage from "@/components/base/AppPage.vue";
import AppPageActionBar from "@/components/base/AppPageActionBar.vue";
import type { AppSelectOption } from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  createGroup,
  deleteGroup,
  getGroupOverview,
  leaveGroup,
  regenerateGroupInviteCode,
  revokeGroupInviteCode,
  transferGroupOwner,
  transitionGroup,
  type GroupOverview,
  type GroupStatus,
  type ManagedGroup,
} from "@/services/groups";
import { listMembers, type ManagedMember } from "@/services/members";
import { memberStatusLabel } from "@/domain/members/status";
import { acceptInvitation } from "@/services/invitations";
import {
  getProfileAccessSummary,
  getProfileGroups,
  type ProfileGroupMembershipData,
} from "@/services/profile";
import { useChatStore } from "@/stores/chat";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

type PageState = "loading" | "ready" | "error";

const scopeStore = useScopeStore();
const chatStore = useChatStore();
const status = ref<PageState>("loading");
const errorMessage = ref("");
const operationError = ref("");
const operationSuccess = ref("");
const memberships = ref<ProfileGroupMembershipData[]>([]);
/** 统计条用：服务端返回的本小区群组总数与使用中数量。 */
const activeGroupCount = computed(
  () =>
    overview.value?.active_group_count ??
    (overview.value?.groups ?? []).filter((group) => group.status === "active").length,
);
const canManage = ref(false);
const isTenantOwner = ref(false);
const createOpen = ref(false);
const joinOpen = ref(false);
const joinCode = ref("");
const joining = ref(false);
const overview = ref<GroupOverview | null>(null);
type GroupEditorView = {
  group_id: string;
  name: string;
  status: GroupStatus;
  version: number;
  is_owner_group: boolean;
  is_group_owner: boolean;
  invite_code: string | null;
  invite_code_expires_at: string | null;
  invite_code_used_count: number;
  invite_code_max_uses: number;
  can_delete: boolean;
  can_manage: boolean;
};
const editingManagedGroup = ref<ManagedGroup | null>(null);
const editingMemberGroup = ref<ProfileGroupMembershipData | null>(null);
const editingGroup = computed<GroupEditorView | null>(() => {
  if (editingManagedGroup.value) {
    return {
      group_id: editingManagedGroup.value.group_id,
      name: editingManagedGroup.value.name,
      status: editingManagedGroup.value.status,
      version: editingManagedGroup.value.version,
      is_owner_group: editingManagedGroup.value.is_owner_group,
      is_group_owner: editingManagedGroup.value.is_group_owner,
      invite_code: editingManagedGroup.value.invite_code,
      invite_code_expires_at: editingManagedGroup.value.invite_code_expires_at,
      invite_code_used_count: editingManagedGroup.value.invite_code_used_count,
      invite_code_max_uses: editingManagedGroup.value.invite_code_max_uses,
      can_delete: editingManagedGroup.value.can_delete,
      can_manage: canManage.value,
    };
  }
  if (editingMemberGroup.value) {
    return {
      group_id: editingMemberGroup.value.group_id,
      name: editingMemberGroup.value.group_name,
      status: editingMemberGroup.value.group_status,
      version: 0,
      is_owner_group: editingMemberGroup.value.is_owner_group,
      is_group_owner: editingMemberGroup.value.is_group_owner,
      invite_code: membershipInviteCode(editingMemberGroup.value) || null,
      invite_code_expires_at: editingMemberGroup.value.invite_code_expires_at,
      invite_code_used_count: editingMemberGroup.value.invite_code_used_count,
      invite_code_max_uses: editingMemberGroup.value.invite_code_max_uses,
      can_delete: false,
      can_manage: false,
    };
  }
  return null;
});
const isOwnerGroupManagement = computed(
  () => Boolean(editingManagedGroup.value?.is_owner_group),
);
const saving = ref(false);
const creating = ref(false);
const createdInvite = ref<{
  code: string;
  groupName: string;
  expiresAt: string | null;
  maxUses: number;
} | null>(null);
const regeneratingCode = ref(false);
const leavingGroup = ref(false);
const groupMembers = ref<ManagedMember[]>([]);
const groupMembersLoading = ref(false);
const groupMembersError = ref("");
const groupMembersHasMore = ref(false);
const groupMembersPreview = computed(() => groupMembers.value.slice(0, 3));
const groupMembersTotal = computed<number | null>(() =>
  editingManagedGroup.value
    ? (editingManagedGroup.value.active_member_count ?? groupMembers.value.length)
    : null,
);
const groupMembersMetricLabel = computed(() =>
  groupMembersTotal.value === null ? "—" : `${groupMembersTotal.value} 人`,
);
const canViewAllGroupMembers = computed(
  () => (groupMembersTotal.value ?? 0) > 3 || groupMembersHasMore.value,
);
const editingStatusLabel = computed(() => {
  const managed = editingManagedGroup.value;
  if (managed) {
    if (managed.status === "active") return "使用中";
    return managed.status === "inactive" ? "已停用" : "已归档";
  }
  const joined = editingMemberGroup.value;
  if (!joined) return "";
  if (joined.group_status === "active") return "使用中";
  return joined.group_status === "inactive" ? "已停用" : "已归档";
});
let groupMembersVersion = 0;
const createName = ref("");
const createReason = ref("");
const groupQuery = ref("");
const groupStatusFilter = ref<"" | GroupStatus>("");
const groupNextCursor = ref<string | null>(null);
const groupHasMore = ref(false);
const loadingMoreGroups = ref(false);
let groupLoadVersion = 0;
const MAX_RETAINED_GROUPS = 200;

const groupStatusOptions: readonly AppSelectOption[] = [
  { value: "", label: "全部状态" },
  { value: "active", label: "使用中" },
  { value: "inactive", label: "已停用" },
  { value: "archived", label: "已归档" },
];

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

/** 需求：操作失败改成弹窗，并且说清怎么办，不再用常驻内联红条。 */
function fail(message: string, title = "操作未完成"): void {
  showOperationError(message, title);
}

function succeed(message: string): void {
  uni.showToast({ title: message, icon: "none" });
}

function reloadGroupOverview(): void {
  void loadPage();
}

async function loadManagedOverview(options: { append?: boolean } = {}) {
  const append = options.append === true;
  if (append && (loadingMoreGroups.value || !groupHasMore.value || !groupNextCursor.value)) {
    return;
  }
  const requestVersion = ++groupLoadVersion;
  if (append) loadingMoreGroups.value = true;
  errorMessage.value = "";
  try {
    const result = await getGroupOverview({
      page_size: 20,
      ...(append && groupNextCursor.value ? { cursor: groupNextCursor.value } : {}),
      ...(groupQuery.value.trim() ? { query: groupQuery.value.trim() } : {}),
      ...(groupStatusFilter.value ? { status: groupStatusFilter.value } : {}),
    });
    if (requestVersion !== groupLoadVersion) return;
    if (append && overview.value) {
      const merged = new Map(
        [...overview.value.groups, ...result.groups].map((group) => [group.group_id, group]),
      );
      overview.value.groups = [...merged.values()].slice(-MAX_RETAINED_GROUPS);
      overview.value.assignable_roles = result.assignable_roles;
      overview.value.next_cursor = result.next_cursor;
      overview.value.has_more = result.has_more;
    } else {
      overview.value = result;
    }
    groupNextCursor.value = result.next_cursor;
    groupHasMore.value = result.has_more;
  } catch (error) {
    if (requestVersion !== groupLoadVersion) return;
    if (append) {
      fail(readableError(error, "更多群组加载失败，请稍后重试"));
      return;
    }
    fail(readableError(error, "群组管理数据加载失败，请稍后重试"));
  } finally {
    if (requestVersion === groupLoadVersion) loadingMoreGroups.value = false;
  }
}

async function loadPage() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    const [nextMemberships, access] = await Promise.all([
      getProfileGroups(),
      getProfileAccessSummary(),
    ]);
    memberships.value = nextMemberships;
    canManage.value = access.can_manage_groups ?? access.can_manage_roles;
    isTenantOwner.value = access.is_tenant_owner ?? access.can_manage_roles;
    if (canManage.value) await loadManagedOverview();
    else overview.value = null;
    status.value = "ready";
    // 群聊未读失败不能影响群组页本身，store 内部已兜底并保留旧快照。
    void chatStore.loadConversations();
  } catch (error) {
    memberships.value = [];
    canManage.value = false;
    overview.value = null;
    status.value = "error";
    errorMessage.value = readableError(error, "我的群组加载失败，请稍后重试");
  }
}

async function joinGroup() {
  const code = joinCode.value.trim().toUpperCase();
  if (!/^[A-Z0-9]{6}$/.test(code) || joining.value) {
    fail("请输入 6 位字母或数字邀请码。");
    return;
  }
  joining.value = true;
  try {
    await acceptInvitation(code, scopeStore);
    joinCode.value = "";
    joinOpen.value = false;
    succeed("已加入群组并切换到对应小区。");
    await loadPage();
  } catch (error) {
    fail(readableError(error, "加入群组失败，请核对邀请码后重试"));
  } finally {
    joining.value = false;
  }
}

/** 状态筛选收进一个动作面板：一行只留「搜索 + 筛选 · 当前状态」。 */
const groupStatusLabel = computed(
  () =>
    groupStatusOptions.find((option) => option.value === groupStatusFilter.value)?.label ??
    "全部",
);

function openGroupStatusFilter() {
  uni.showActionSheet({
    itemList: groupStatusOptions.map((option) => option.label),
    success(result) {
      const picked = groupStatusOptions[result.tapIndex];
      if (!picked || picked.value === groupStatusFilter.value) return;
      groupStatusFilter.value = picked.value as "" | GroupStatus;
      void loadManagedOverview();
    },
  });
}

let groupQueryTimer: ReturnType<typeof setTimeout> | null = null;

function handleGroupQueryInput(event: unknown) {
  groupQuery.value = (event as { detail: { value: string } }).detail.value;
  if (groupQueryTimer) clearTimeout(groupQueryTimer);
  groupQueryTimer = setTimeout(() => void loadManagedOverview(), 250);
}

function applyGroupQuery() {
  if (groupQueryTimer) clearTimeout(groupQueryTimer);
  void loadManagedOverview();
}

function loadMoreGroups() {
  void loadManagedOverview({ append: true });
}

function openCreate() {
  if (!canManage.value) {
    uni.navigateTo({
      url: "/pages/profile/permissions/index?permission=member.manage",
    });
    return;
  }
  createOpen.value = true;
}

function closeCreate() {
  if (creating.value) return;
  createOpen.value = false;
  createName.value = "";
  createReason.value = "";
}

/** 空态主按钮：能管理就新建，否则只能走邀请码。 */
function handleEmptyAction() {
  if (canManage.value) openCreate();
  else joinOpen.value = true;
}

function toggleCreate() {
  if (createOpen.value) {
    closeCreate();
    return;
  }
  openCreate();
}

async function handleCreate() {
  if (creating.value) return;
  const name = createName.value.trim();
  const reason = createReason.value.trim();
  if (name.length < 2) {
    fail("请填写至少 2 个字的群组名称。");
    return;
  }
  creating.value = true;
  try {
    // 显式传当前小区：群组按小区隔离，避免新建的组落到别的社区。
    const created = await createGroup(name, reason, scopeStore.communityId || undefined);
    createName.value = "";
    createReason.value = "";
    createOpen.value = false;
    // 先把 6 位邀请码展示出来，再刷新列表；列表刷新失败不能挡住邀请码。
    createdInvite.value = {
      code: created.invite_code ?? "",
      groupName: created.name,
      expiresAt: created.invite_code_expires_at,
      maxUses: created.invite_code_max_uses,
    };
    void loadManagedOverview();
  } catch (error) {
    fail(readableError(error, "群组创建失败，请稍后重试"));
  } finally {
    creating.value = false;
  }
}

function closeCreatedInvite() {
  createdInvite.value = null;
}

async function copyInviteCode(code: string | null | undefined) {
  if (!code) return;
  try {
    await uni.setClipboardData({ data: code });
    uni.showToast({ title: "邀请码已复制", icon: "none" });
  } catch {
    fail("复制失败，请手动记录邀请码。", "复制失败");
  }
}

const inviteCodeByGroupId = computed<Record<string, string>>(() => {
  const codes: Record<string, string> = {};
  for (const group of overview.value?.groups ?? []) {
    if (group.invite_code) codes[group.group_id] = group.invite_code;
  }
  return codes;
});

function membershipInviteCode(membership: ProfileGroupMembershipData): string {
  return membership.invite_code ?? inviteCodeByGroupId.value[membership.group_id] ?? "";
}

function inviteExpiryLabel(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function inviteUsageLabel(used: number, max: number): string {
  return max > 0 ? `已用 ${used}/${max}` : "";
}

const editingMembership = computed(
  () =>
    memberships.value.find(
      (membership) => membership.group_id === editingGroup.value?.group_id,
    ) ?? null,
);

async function regenerateCode() {
  const group = editingManagedGroup.value;
  if (!group || !canManage.value || regeneratingCode.value) return;
  const hasCode = Boolean(group.invite_code);
  const modal = await uni.showModal({
    title: hasCode ? "重新生成邀请码" : "生成邀请码",
    content: hasCode
      ? "旧邀请码会立即失效，已加入的成员不受影响。"
      : "生成后成员可凭 6 位邀请码加入这个群组。",
    confirmText: hasCode ? "确认生成" : "生成",
  });
  if (!modal.confirm) return;
  regeneratingCode.value = true;
  try {
    const result = await regenerateGroupInviteCode(group.group_id);
    editingManagedGroup.value = {
      ...group,
      invite_code: result.code,
      invite_code_expires_at: result.expires_at,
      invite_code_used_count: result.used_count,
      invite_code_max_uses: result.max_uses,
    };
    await loadManagedOverview();
    uni.showToast({
      title: hasCode ? "邀请码已更新" : "邀请码已生成",
      icon: "success",
    });
  } catch (error) {
    fail(readableError(error, "邀请码生成失败，请稍后重试"));
  } finally {
    regeneratingCode.value = false;
  }
}

async function revokeCode() {
  const group = editingManagedGroup.value;
  if (!group || !canManage.value || regeneratingCode.value) return;
  const modal = await uni.showModal({
    title: "停用邀请码",
    content: "停用后该邀请码立即失效，已加入的成员不受影响。",
    confirmText: "停用",
  });
  if (!modal.confirm) return;
  regeneratingCode.value = true;
  try {
    await revokeGroupInviteCode(group.group_id);
    editingManagedGroup.value = {
      ...group,
      invite_code: null,
      invite_code_expires_at: null,
      invite_code_used_count: 0,
      invite_code_max_uses: 0,
    };
    await loadManagedOverview();
    uni.showToast({ title: "邀请码已停用", icon: "none" });
  } catch (error) {
    fail(readableError(error, "邀请码停用失败，请稍后重试"));
  } finally {
    regeneratingCode.value = false;
  }
}

function chooseActionSheet(itemList: string[]): Promise<number> {
  return new Promise((resolve, reject) => {
    uni.showActionSheet({
      itemList,
      success: (result) => resolve(result.tapIndex),
      fail: reject,
    });
  });
}

async function handleLeave() {
  const group = editingGroup.value;
  if (!group || leavingGroup.value) return;
  const modal = await uni.showModal({
    title: `退出${group.name}`,
    content: group.is_group_owner
      ? "你是群主。有其它成员时会自动移交给最早加入的成员；没有其它成员时会删除这个空群组。"
      : "退出后将失去该群组的权限，可凭邀请码重新加入。",
    confirmText: "退出",
  });
  if (!modal.confirm) return;
  leavingGroup.value = true;
  try {
    const result = await leaveGroup(group.group_id, {});
    closeEditor();
    await loadPage();
    uni.showToast({
      title: result.group_deleted
        ? "已退出并删除空群组"
        : result.granted_member_manage
          ? "已退出，新群主需重新登录"
          : "已退出群组",
      icon: "success",
    });
  } catch (error) {
    fail(readableError(error, "退出群组失败，请稍后重试"));
  } finally {
    leavingGroup.value = false;
  }
}

async function handleTransfer() {
  const group = editingGroup.value;
  if (!group || !group.can_manage || !group.is_group_owner) return;
  try {
    const page = await listMembers({ group_id: group.group_id, page_size: 50 });
    const seenUserIds = new Set<string>();
    const candidates = page.items.filter((member) => {
      if (
        member.group_id !== group.group_id ||
        member.is_self ||
        member.status !== "active" ||
        seenUserIds.has(member.user_id)
      ) {
        return false;
      }
      seenUserIds.add(member.user_id);
      return true;
    });
    if (!candidates.length) {
      fail("该群组没有其他可移交的成员。", "无法移交");
      return;
    }
    const index = await chooseActionSheet(candidates.map((member) => member.display_name));
    const picked = candidates[index];
    if (!picked) return;
    const modal = await uni.showModal({
      title: "移交群主",
      content: `确认把群主移交给 ${picked.display_name}？`,
      confirmText: "确认移交",
    });
    if (!modal.confirm) return;
    const result = await transferGroupOwner(group.group_id, picked.user_id);
    closeEditor();
    await loadPage();
    uni.showToast({
      title: result.granted_member_manage
        ? "群主已移交，新群主需重新登录"
        : "群主已移交",
      icon: "success",
    });
  } catch (error) {
    fail(readableError(error, "移交群主失败，请稍后重试"));
  }
}

function resetGroupMembers() {
  groupMembersVersion += 1;
  groupMembers.value = [];
  groupMembersError.value = "";
  groupMembersHasMore.value = false;
  groupMembersLoading.value = false;
}

async function loadGroupMembers(groupId: string) {
  if (!groupId) return;
  const version = ++groupMembersVersion;
  groupMembersLoading.value = true;
  groupMembersError.value = "";
  try {
    const page = await listMembers({
      group_id: groupId,
      page_size: 20,
    });
    if (version !== groupMembersVersion) return;
    groupMembers.value = page.items.filter((member) => member.status !== "removed");
    groupMembersHasMore.value = page.has_more;
  } catch (error) {
    if (version === groupMembersVersion) {
      groupMembersError.value = readableError(error, "群组成员加载失败，请稍后重试");
    }
  } finally {
    if (version === groupMembersVersion) groupMembersLoading.value = false;
  }
}

function openEditor(group: ManagedGroup) {
  editingMemberGroup.value = null;
  editingManagedGroup.value = group;
  resetGroupMembers();
  void loadGroupMembers(group.group_id);
}

function closeEditor() {
  if (!saving.value) {
    editingManagedGroup.value = null;
    editingMemberGroup.value = null;
    resetGroupMembers();
  }
}

function canEditGroupMember(member: ManagedMember): boolean {
  return !member.is_self && !member.is_owner && !member.is_group_owner;
}

function openGroupMemberEditor(member: ManagedMember) {
  if (!canEditGroupMember(member)) return;
  uni.navigateTo({
    url: `/pages/profile/members/index?group_id=${encodeURIComponent(member.group_id)}&membership_id=${encodeURIComponent(member.membership_id)}`,
  });
}

function openGroupMembers() {
  const group = editingManagedGroup.value;
  if (!group) return;
  const groupId = group.group_id;
  closeEditor();
  uni.navigateTo({
    url: `/pages/profile/members/index?group_id=${encodeURIComponent(groupId)}`,
  });
}

function openReports() {
  const group = editingGroup.value;
  if (!group || !canManage.value || !group.can_manage) return;
  const groupId = group.group_id;
  closeEditor();
  uni.navigateTo({
    url: `/pages/chat/reports/index?group_id=${encodeURIComponent(groupId)}`,
  });
}

/** 加入区固定按成员身份打开：只展示邀请码和退出，不串到管理弹窗。 */
function openMembership(membership: ProfileGroupMembershipData) {
  editingManagedGroup.value = null;
  editingMemberGroup.value = membership;
}

/** 负责人组只允许建群人或租户负责人打开管理入口。 */
function canManageOwnerGroup(membership: ProfileGroupMembershipData): boolean {
  return (
    membership.is_owner_group &&
    canManage.value &&
    (isTenantOwner.value || membership.is_group_owner)
  );
}

async function openOwnerGroupManagement(membership: ProfileGroupMembershipData) {
  let group = overview.value?.groups.find(
    (item) => item.group_id === membership.group_id,
  );
  if (!group) {
    // 负责人组没有 primary_community_id，列表按名称搜索比继续翻页更直接。
    groupQuery.value = "";
    groupStatusFilter.value = "";
    try {
      const result = await getGroupOverview({
        page_size: 50,
        query: membership.group_name,
      });
      group = result.groups.find(
        (item) => item.group_id === membership.group_id,
      );
    } catch (error) {
      fail(readableError(error, "负责人组信息加载失败，请稍后重试。"), "无法管理负责人组");
      return;
    }
  }
  if (!group) {
    fail("负责人组信息还没有加载完，请稍后重试。", "无法管理负责人组");
    return;
  }
  openEditor(group);
}

/** 我管理的群组全部归入管理区；负责人组仍保留在“我加入的群组”。 */
const managedGroups = computed(() =>
  (overview.value?.groups ?? []).filter((group) => !group.is_owner_group),
);

/**
 * 按小区分组：群组归属于哪个小区就显示在哪个分组下，
 * 保证「每个小区分开」，不会把 A 小区的组和 B 小区的组混在一列。
 * community_id 为空的历史跨小区组单独归到「跨小区协作组」。
 */
const managedGroupSections = computed(() => {
  const buckets = new Map<string, { title: string; groups: typeof managedGroups.value }>();
  for (const group of managedGroups.value) {
    const key = group.community_id ?? "__tenant_wide__";
    const title = group.community_id ? group.community_name || "未命名小区" : "跨小区协作组";
    const bucket = buckets.get(key);
    if (bucket) {
      bucket.groups.push(group);
    } else {
      buckets.set(key, { title, groups: [group] });
    }
  }
  // 跨小区组固定排最后，避免和真实小区混排
  return [...buckets.entries()]
    .sort(([a], [b]) => (a === "__tenant_wide__" ? 1 : b === "__tenant_wide__" ? -1 : 0))
    .map(([key, value]) => ({ key, ...value }));
});
const managedGroupIds = computed(
  () => new Set(managedGroups.value.map((group) => group.group_id)),
);
/** 加入区只显示未管理的群组；负责人组不受管理优先规则影响。 */
const joinedOnlyGroups = computed(() =>
  memberships.value.filter(
    (membership) =>
      membership.is_owner_group || !managedGroupIds.value.has(membership.group_id),
  ),
);

/** 普通成员拿不到管理概览，不能再显示“本小区共 0 个群组”。 */
const groupStatsText = computed(() => {
  if (!canManage.value || !overview.value) {
    return `已加入 ${joinedOnlyGroups.value.length} 个群组`;
  }
  const total = overview.value.total_groups ?? overview.value.groups.length;
  return `本小区共 ${total} 个群组 · ${activeGroupCount.value} 个使用中`;
});

/** 一个群组都没有时（既没加入也没管理），走统一的空态。 */
const hasAnyGroup = computed(
  () => joinedOnlyGroups.value.length > 0 || managedGroups.value.length > 0,
);

function statusLabel(group: ManagedGroup): string {
  if (group.is_owner_group) return "负责人组";
  return group.status === "active" ? "使用中" : "已停用";
}

const SCOPE_LABELS: Record<string, string> = {
  COMMUNITY_SET: "仅当前小区",
  BUILDING_SET: "指定楼栋",
  TEAM_SET: "所在群组资产",
  SELF: "本人资产",
  TENANT_ALL: "全部小区",
};

function scopeLabel(scope: string): string {
  return SCOPE_LABELS[scope] ?? scope;
}

/** 群名称优先显示我给这个群起的备注，方便在多个同名群里区分。 */
function groupDisplayName(membership: {
  group_name: string;
  my_remark?: string | null;
}): string {
  const remark = (membership.my_remark ?? "").trim();
  return remark || membership.group_name;
}

function conversationPreview(groupId: string): string {
  const last = chatStore.conversationFor(groupId)?.last_message;
  if (!last) return "";
  const content = last.message_type === "image" ? "[图片]" : last.preview;
  return `${last.sender_name}：${content}`;
}

function conversationUnread(groupId: string): number {
  return chatStore.conversationFor(groupId)?.unread_count ?? 0;
}

function unreadBadgeLabel(count: number): string {
  return count > 99 ? "99+" : String(count);
}

function openChat(groupId: string, name: string): void {
  uni.navigateTo({
    url: `/pages/chat/room/index?group_id=${encodeURIComponent(groupId)}&group_name=${encodeURIComponent(name)}`,
  });
}

async function handleStatus() {
  const target = editingGroup.value;
  if (
    !target ||
    saving.value ||
    !target.can_manage ||
    target.version < 1 ||
    target.is_owner_group
  ) {
    return;
  }
  const action = target.status === "active" ? "deactivate" : "restore";
  const verb = action === "deactivate" ? "停用" : "恢复";
  const modal = await uni.showModal({
    title: `${verb}${target.name}`,
    content: action === "deactivate" ? "成员会话将失效，群组资产不再可见。" : "群组恢复后成员需重新登录。",
    editable: true,
    placeholderText: `${verb}原因（选填）`,
    confirmText: `确认${verb}`,
  });
  const reason = modal.content?.trim() ?? "";
  if (!modal.confirm) return;
  saving.value = true;
  try {
    await transitionGroup(target.group_id, action, {
      expected_version: target.version,
      reason,
    });
    await loadManagedOverview();
  } catch (error) {
    fail(readableError(error, `${verb}失败，请稍后重试`));
  } finally {
    saving.value = false;
  }
}

async function handleDelete() {
  const target = editingGroup.value;
  if (
    !target ||
    !target.can_manage ||
    !target.can_delete ||
    target.version < 1 ||
    saving.value
  ) {
    return;
  }
  const modal = await uni.showModal({
    title: `删除${target.name}`,
    content: "仅无其他成员和邀请历史的空群组可删除，删除后不可恢复。",
    editable: true,
    placeholderText: "删除原因（选填）",
    confirmText: "确认删除",
  });
  const reason = modal.content?.trim() ?? "";
  if (!modal.confirm) return;
  saving.value = true;
  try {
    await deleteGroup(target.group_id, { expected_version: target.version, reason });
    await loadManagedOverview();
  } catch (error) {
    fail(readableError(error, "群组删除失败，请稍后重试"));
  } finally {
    saving.value = false;
  }
}

onShow(() => {
  void loadPage().then(() => {
    const current = editingManagedGroup.value;
    if (!current) return;
    const latest = overview.value?.groups.find(
      (group) => group.group_id === current.group_id,
    );
    if (latest) editingManagedGroup.value = latest;
    void loadGroupMembers(current.group_id);
  });
});
onUnload(() => {
  groupLoadVersion += 1;
  groupMembersVersion += 1;
  if (groupQueryTimer) clearTimeout(groupQueryTimer);
});
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    title=""
    :state="status === 'ready' ? null : status"
    :state-title="status === 'loading' ? '正在加载我的群组' : '我的群组加载失败'"
    :state-description="errorMessage"
    :state-action-label="status === 'error' ? '重新加载' : ''"
    @state-action="loadPage"
  >
    <view v-if="operationError" class="group-error-action" data-testid="group-error-retry">
      <AppButton variant="secondary" :block="false" @click="reloadGroupOverview">重新加载群组</AppButton>
    </view>

    <section class="membership-section">
      <view class="section-heading">
        <text class="section-title">我加入的群组</text>
        <text class="section-count">{{ joinedOnlyGroups.length }}</text>
      </view>
      <text class="section-meta" data-testid="group-stats">
        {{ groupStatsText }}
      </text>
      <view v-if="joinedOnlyGroups.length" class="membership-list">
        <view
          v-for="membership in joinedOnlyGroups"
          :key="membership.group_id"
          class="membership-row membership-row--clickable"
          role="button"
          data-testid="joined-group-row"
          @click="openChat(membership.group_id, groupDisplayName(membership))"
        >
          <view class="membership-row__icon">
            <AppIcon name="users" tone="primary" :size="25" decorative />
          </view>
          <view class="membership-row__copy">
            <text class="membership-row__title">{{ groupDisplayName(membership) }}</text>
            <view class="membership-row__sub">
              <text class="membership-row__role">{{ membership.role_name }}</text>
              <text class="membership-row__sep">·</text>
              <text class="membership-row__scope">{{ scopeLabel(membership.data_scope_type) }}</text>
              <view
                v-if="membershipInviteCode(membership)"
                class="membership-row__invite"
                role="button"
                aria-label="复制邀请码"
                @click.stop="copyInviteCode(membershipInviteCode(membership))"
              >
                <AppIcon name="copy" tone="primary" :size="13" decorative />
                <text>邀请码 {{ membershipInviteCode(membership) }}</text>
              </view>
            </view>
            <text
              v-if="membershipInviteCode(membership) && membership.invite_code_expires_at"
              class="membership-row__invite-meta"
            >
              {{ inviteExpiryLabel(membership.invite_code_expires_at) }} 到期
              · {{ inviteUsageLabel(membership.invite_code_used_count, membership.invite_code_max_uses) }}
            </text>
            <text
              v-if="conversationPreview(membership.group_id)"
              class="membership-row__chat"
              data-testid="group-chat-preview"
            >{{ conversationPreview(membership.group_id) }}</text>
          </view>
          <text
            v-if="conversationUnread(membership.group_id) > 0"
            class="chat-unread-badge"
            data-testid="group-chat-unread"
          >{{ unreadBadgeLabel(conversationUnread(membership.group_id)) }}</text>
          <button
            v-if="canManageOwnerGroup(membership)"
            class="membership-row__manage"
            data-testid="owner-group-manage"
            aria-label="管理负责人组"
            @click.stop="openOwnerGroupManagement(membership)"
          >
            <AppIcon name="gear-six" tone="primary" :size="24" decorative />
          </button>
          <button
            v-else
            class="membership-row__manage"
            data-testid="joined-group-membership"
            aria-label="查看群组成员身份"
            @click.stop="openMembership(membership)"
          >
            <AppIcon name="gear-six" tone="primary" :size="24" decorative />
          </button>
          <text v-if="membership.is_owner_group" class="membership-row__owner">负责人组</text>
          <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
        </view>
      </view>
      <!-- 需求：空态与「暂无商铺」同一套白卡样式，动作放进卡内；此时底部动作条不再重复 -->
      <AppStatePanel
        v-else-if="!hasAnyGroup"
        class="group-onboard"
        data-testid="group-empty"
        kind="empty"
        title="还没有群组"
        description="群组决定成员默认拿到什么角色、能看哪些资产。"
        :hide-icon="true"
        :action-label="canManage ? '新建群组' : '用邀请码加入'"
        :secondary-action-label="canManage ? '用邀请码加入' : ''"
        @action="handleEmptyAction"
        @secondary-action="joinOpen = true"
      />
    </section>

    <section v-if="canManage && managedGroups.length" class="group-section">
      <view class="section-heading">
        <text class="section-title">我管理的群组</text>
        <text class="section-count">{{ managedGroups.length }}</text>
      </view>
      <view v-if="managedGroups.length" class="group-filter-row">
        <view class="group-search">
          <AppIcon name="magnifying-glass" tone="muted" :size="18" decorative />
          <input
            class="group-search__input"
            :value="groupQuery"
            placeholder="搜索群组名称"
            @input="handleGroupQueryInput"
            @confirm="applyGroupQuery"
          />
        </view>
        <button class="group-filter-chip" data-testid="group-status-filter" @click="openGroupStatusFilter">
          <!-- 漏斗用三条递减横线画出来：与商铺页筛选键同一画法，项目里没有 funnel 图标 -->
          <view class="group-filter-chip__ico" aria-hidden="true">
            <view class="group-filter-chip__bar group-filter-chip__bar--wide" />
            <view class="group-filter-chip__bar group-filter-chip__bar--mid" />
            <view class="group-filter-chip__bar group-filter-chip__bar--narrow" />
          </view>
          <text>{{ groupStatusLabel }}</text>
        </button>
      </view>
      <view class="group-list">
        <!-- 按小区分组：每个小区一块，避免多小区的群组混在一起 -->
        <view
          v-for="section in managedGroupSections"
          :key="section.key"
          class="group-community"
          :data-testid="`group-community-${section.key}`"
        >
          <view class="group-community__head">
            <text class="group-community__title">{{ section.title }}</text>
            <text class="group-community__count">{{ section.groups.length }} 个群组</text>
          </view>
        <article
          v-for="group in section.groups"
          :key="group.group_id"
          class="group-row group-row--clickable"
          role="button"
          data-testid="managed-group-row"
          @click="openChat(group.group_id, group.name)"
        >
          <view class="group-row__icon">
            <AppIcon name="users" tone="primary" :size="25" decorative />
          </view>
          <view class="group-row__copy">
            <text class="group-row__title">{{ group.name }}</text>
            <text class="group-row__meta">
              {{ group.active_member_count }} 位成员 · 邀请码 {{ group.invite_code || "未生成" }}
            </text>
            <text
              v-if="group.invite_code && group.invite_code_expires_at"
              class="group-row__invite-meta"
            >
              {{ inviteExpiryLabel(group.invite_code_expires_at) }} 到期
              · {{ inviteUsageLabel(group.invite_code_used_count, group.invite_code_max_uses) }}
            </text>
            <text
              v-if="conversationPreview(group.group_id)"
              class="group-row__chat"
              data-testid="group-chat-preview"
            >{{ conversationPreview(group.group_id) }}</text>
          </view>
          <text
            v-if="conversationUnread(group.group_id) > 0"
            class="chat-unread-badge"
            data-testid="group-chat-unread"
          >{{ unreadBadgeLabel(conversationUnread(group.group_id)) }}</text>
          <text
            v-if="group.is_owner_group || group.status !== 'active'"
            class="group-status"
            :class="{ 'group-status--muted': group.status !== 'active' }"
          >{{ statusLabel(group) }}</text>
          <button
            class="group-row__manage"
            data-testid="managed-group-editor"
            aria-label="配置群组"
            @click.stop="openEditor(group)"
          >
            <AppIcon name="gear-six" tone="primary" :size="24" decorative />
          </button>
          <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
        </article>
        </view>
      </view>
      <text
        v-if="!managedGroups.length && (groupQuery.trim() || groupStatusFilter)"
        class="group-empty"
      >
        没有找到符合条件的群组，可调整名称或状态筛选。
      </text>
      <text v-if="groupHasMore" class="group-more" role="button" @click="loadMoreGroups">
        {{ loadingMoreGroups ? "加载中…" : "加载更多群组" }}
      </text>
    </section>

    <template #footer>
      <AppPageActionBar v-if="hasAnyGroup || joinOpen">
        <template #form>
          <view v-if="joinOpen" class="join-panel">
            <AppFormField
              v-model="joinCode"
              label="群组邀请码"
              placeholder="请输入 6 位邀请码"
              :maxlength="6"
              :disabled="joining"
            />
            <view class="join-panel__actions">
              <AppButton variant="secondary" :disabled="joining" @click="joinOpen = false">取消</AppButton>
              <AppButton :loading="joining" data-testid="group-join-submit" @click="joinGroup">确认加入</AppButton>
            </view>
          </view>
        </template>
        <template v-if="hasAnyGroup">
          <AppButton
            variant="ghost"
            data-testid="group-join-entry"
            @click="joinOpen = !joinOpen"
          >加入群组</AppButton>
          <AppButton
            data-testid="group-create-entry"
            @click="toggleCreate"
          >
            <AppIcon v-if="canManage" name="plus" tone="inverse" :size="18" decorative />
            <text>{{ canManage ? "新建群组" : "仅物业负责人可创建" }}</text>
          </AppButton>
        </template>
      </AppPageActionBar>
    </template>

    <view
      v-if="canManage && createOpen"
      class="group-create-sheet"
      role="dialog"
      aria-modal="true"
      aria-label="新建群组"
      data-testid="group-create-sheet"
    >
      <view class="group-create-sheet__backdrop" @click="closeCreate" @touchmove.stop />
      <view class="group-create-sheet__panel">
        <view class="group-create-sheet__header" @touchmove.stop>
          <text class="group-create-sheet__title">新建群组</text>
          <view class="group-create-sheet__close" role="button" aria-label="关闭新建群组" @click="closeCreate">×</view>
        </view>
        <scroll-view class="group-create-sheet__content" scroll-y :show-scrollbar="false">
          <view class="group-create-sheet__form" :aria-busy="creating">
            <AppFormField
              v-model="createName"
              label="群组名称"
              required
              placeholder="例如：夜班巡检组"
              :maxlength="50"
              :disabled="creating"
            />
            <AppFormField
              v-model="createReason"
              label="创建原因（选填）"
              placeholder="例如：建立夜班分工"
              :maxlength="200"
              :disabled="creating"
            />
          </view>
        </scroll-view>
        <view class="group-create-sheet__footer" @touchmove.stop>
          <AppButton variant="secondary" :block="false" :disabled="creating" data-testid="group-create-cancel" @click="closeCreate">取消</AppButton>
          <AppButton :block="false" :loading="creating" :disabled="creating" data-testid="group-create-submit" @click="handleCreate">创建群组</AppButton>
        </view>
      </view>
    </view>

    <view
      v-if="createdInvite"
      class="group-create-sheet"
      role="dialog"
      aria-modal="true"
      aria-label="群组已创建"
      data-testid="group-invite-result"
    >
      <view class="group-create-sheet__backdrop" @click="closeCreatedInvite" @touchmove.stop />
      <view class="group-create-sheet__panel group-invite-result">
        <view class="group-create-sheet__header" @touchmove.stop>
          <text class="group-create-sheet__title">群组已创建</text>
          <view class="group-create-sheet__close" role="button" aria-label="关闭邀请码" @click="closeCreatedInvite">×</view>
        </view>
        <view class="group-invite-result__body">
          <text class="group-invite-result__name">{{ createdInvite.groupName }}</text>
          <text class="group-invite-result__label">邀请码</text>
          <text class="group-invite-result__code">{{ createdInvite.code }}</text>
          <text v-if="createdInvite.expiresAt" class="group-invite-result__hint">
            {{ inviteExpiryLabel(createdInvite.expiresAt) }} 到期 · 最多使用 {{ createdInvite.maxUses }} 次。
          </text>
          <text class="group-invite-result__hint">
            把 6 位邀请码发给同事，对方在「我的群组 → 加入群组」输入即可加入。
          </text>
        </view>
        <view class="group-create-sheet__footer" @touchmove.stop>
          <AppButton variant="secondary" :block="false" @click="copyInviteCode(createdInvite.code)">复制邀请码</AppButton>
          <AppButton :block="false" data-testid="group-invite-result-done" @click="closeCreatedInvite">完成</AppButton>
        </view>
      </view>
    </view>

    <view
      v-if="editingGroup"
      class="group-create-sheet group-editor-sheet"
      role="dialog"
      aria-modal="true"
      :aria-label="`配置${editingGroup.name}`"
      data-testid="group-editor"
    >
      <view class="group-create-sheet__backdrop" @click="closeEditor" @touchmove.stop />
      <view class="group-create-sheet__panel">
        <view class="group-create-sheet__header" @touchmove.stop>
          <text class="group-create-sheet__title">配置 {{ editingGroup.name }}</text>
          <view class="group-create-sheet__close" role="button" aria-label="关闭群组配置" @click="closeEditor">×</view>
        </view>
        <scroll-view class="group-editor-scroll" scroll-y :show-scrollbar="false">
          <view class="group-editor-card group-overview" data-testid="group-editor-overview">
            <view class="group-overview__item">
              <text class="group-overview__label">成员</text>
              <text class="group-overview__value">{{ groupMembersMetricLabel }}</text>
            </view>
            <view class="group-overview__item">
              <text class="group-overview__label">状态</text>
              <text class="group-overview__value">{{ editingStatusLabel }}</text>
            </view>
            <view class="group-overview__item">
              <text class="group-overview__label">邀请码</text>
              <text class="group-overview__value">{{ editingGroup.invite_code ? "已生成" : "未生成" }}</text>
            </view>
          </view>

          <view class="group-editor-card group-invite-card" data-testid="group-editor-invite">
            <view class="group-invite-card__head">
              <text class="group-invite-card__label">邀请码</text>
            </view>
            <view class="group-invite-card__main">
              <text
                class="group-invite-card__code"
                :class="{ 'group-invite-card__code--empty': !editingGroup.invite_code }"
              >{{ editingGroup.invite_code || "未生成" }}</text>
              <button
                v-if="editingGroup.invite_code"
                class="group-invite-card__copy"
                aria-label="复制邀请码"
                @click="copyInviteCode(editingGroup.invite_code)"
              >
                <AppIcon name="copy" tone="warning" size="md" decorative />
              </button>
            </view>
            <text
              v-if="editingGroup.invite_code && editingGroup.invite_code_expires_at"
              class="group-invite-card__meta"
            >
              {{ inviteExpiryLabel(editingGroup.invite_code_expires_at) }} 到期
              · {{ inviteUsageLabel(editingGroup.invite_code_used_count, editingGroup.invite_code_max_uses) }}
            </text>
            <view v-if="editingGroup.can_manage" class="group-invite-card__actions">
              <button
                class="group-invite-card__action"
                :disabled="regeneratingCode"
                @click="regenerateCode"
              >{{ editingGroup.invite_code ? "重新生成" : "生成邀请码" }}</button>
              <button
                v-if="editingGroup.invite_code"
                class="group-invite-card__action group-invite-card__action--muted"
                :disabled="regeneratingCode"
                @click="revokeCode"
              >停用</button>
            </view>
          </view>

          <view v-if="editingGroup.can_manage" class="group-editor-card group-members-card" data-testid="group-members">
            <view class="group-members__head">
              <text class="group-members__title">成员</text>
              <view class="group-members__head-end">
                <text class="group-members__count">{{ groupMembersMetricLabel }}</text>
                <button v-if="canViewAllGroupMembers" class="group-members__all" @click="openGroupMembers">查看全部</button>
              </view>
            </view>
            <text v-if="groupMembersLoading && !groupMembers.length" class="group-members__hint">正在加载成员…</text>
            <text v-else-if="groupMembersError" class="group-members__error">{{ groupMembersError }}</text>
            <text v-else-if="!groupMembers.length" class="group-members__hint">群组还没有其他成员。</text>
            <view v-else class="group-members__list">
              <view
                v-for="member in groupMembersPreview"
                :key="member.membership_id"
                class="group-member-row"
              >
                <view class="group-member-row__copy">
                  <text class="group-member-row__name">{{ member.display_name }}</text>
                  <text class="group-member-row__meta">{{ member.role_name }} · {{ memberStatusLabel(member.status) }}</text>
                </view>
                <text v-if="!canEditGroupMember(member)" class="group-member-row__protected">
                  {{ member.is_self ? "当前账号" : "受保护" }}
                </text>
                <AppButton
                  v-else
                  :block="false"
                  variant="ghost"
                  @click="openGroupMemberEditor(member)"
                >编辑</AppButton>
              </view>
            </view>
          </view>

          <view
            v-if="canManage && editingGroup.can_manage"
            class="group-editor-card group-reports-card"
          >
            <text class="group-editor-card__title">内容安全</text>
            <button
              class="editor-action"
              data-testid="group-reports-entry"
              @click="openReports"
            >
              <text class="editor-action__label">举报处理</text>
              <AppIcon name="arrow-right" tone="muted" :size="16" decorative />
            </button>
          </view>

          <view
            v-if="!isOwnerGroupManagement && ((editingGroup.can_manage && editingGroup.is_group_owner) || editingMembership)"
            class="group-editor-card group-actions-card"
          >
            <text class="group-editor-card__title">群组操作</text>
            <view class="group-actions__row">
              <AppButton
                v-if="editingGroup.can_manage && editingGroup.is_group_owner"
                variant="secondary"
                :block="false"
                data-testid="group-editor-transfer"
                @click="handleTransfer"
              >移交群主</AppButton>
              <AppButton
                v-if="editingMembership"
                variant="ghost"
                :block="false"
                :loading="leavingGroup"
                data-testid="group-editor-leave"
                @click="handleLeave"
              >退出群组</AppButton>
            </view>
          </view>

          <view v-if="editingGroup.can_manage && !editingGroup.is_owner_group" class="group-editor-card group-more-actions-card">
            <text class="group-more-actions-card__title">更多操作</text>
            <button
              class="editor-action"
              :class="{ 'editor-action--danger': editingGroup.status === 'active' }"
              data-testid="group-editor-toggle-status"
              @click="handleStatus"
            >
              <text class="editor-action__label">{{ editingGroup.status === 'active' ? '停用群组' : '恢复群组' }}</text>
            </button>
            <button
              v-if="editingGroup.can_delete"
              class="editor-action editor-action--danger"
              data-testid="group-editor-delete"
              @click="handleDelete"
            >
              <text class="editor-action__label">删除群组</text>
            </button>
          </view>
        </scroll-view>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.group-section,
.membership-section {
  padding: $spacing-3 0;
  border-bottom: 2rpx solid $color-border;
}

.membership-row__icon {
  display: flex;
  width: 72rpx;
  height: 72rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-primary-soft;
  border-radius: $radius-md;
}

.membership-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.join-panel {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1-5;
  background: $color-surface;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-card;
}

.join-panel__actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-1-5;
}

.membership-list,
.group-list {
  overflow: hidden;
  margin-top: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

/* 小区分组标题：让「每个小区分开」在列表上直接可见 */
.group-community + .group-community {
  border-top: 2rpx solid $color-border-subtle;
}

.group-community__head {
  display: flex;
  padding: $spacing-1-5 $spacing-2 $spacing-1;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  background: $color-surface-warm;
}

.group-community__title {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}

.group-community__count {
  color: $color-text-muted;
  font-size: $font-micro;
}

.membership-row,
.group-row {
  display: flex;
  min-height: 132rpx;
  padding: $spacing-1-5 $spacing-2;
  align-items: center;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
}

.membership-row:last-child,
.group-row:last-child {
  border-bottom: 0;
}

.membership-row--clickable:active,
.group-row--clickable:active {
  background: $color-surface-subtle;
}

.group-row__icon {
  display: flex;
  width: 72rpx;
  height: 72rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-primary-soft;
  border-radius: $radius-md;
}

.group-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}

.membership-row__title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 42rpx;
}

.membership-row__owner {
  padding: 2rpx $spacing-1;
  color: $color-membership-strong;
  font-size: $font-caption;
  line-height: 32rpx;
  background: $color-membership-soft;
  border-radius: $radius-pill;
}

.membership-row__manage {
  display: flex;
  width: $touch-min;
  min-height: $touch-min;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  margin: 0;
  padding: 0;
  background: transparent;
  border: 0;
}

.membership-row__manage::after {
  border: 0;
}

.group-row__manage {
  display: flex;
  width: $touch-min;
  min-height: $touch-min;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  margin: 0;
  padding: 0;
  background: transparent;
  border: 0;
}

.group-row__manage::after {
  border: 0;
}

.membership-row__chat,
.group-row__chat {
  display: block;
  overflow: hidden;
  margin-top: 2rpx;
  color: $color-text-muted;
  font-size: 21rpx;
  line-height: 30rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-unread-badge {
  display: inline-flex;
  min-width: 34rpx;
  padding: 2rpx 10rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-text-inverse;
  font-size: $font-caption;
  font-weight: 800;
  line-height: 30rpx;
  background: $color-error;
  border-radius: $radius-pill;
}

.section-heading,
.advanced-toggle,
.all-scope-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.section-title,
.group-row__title,
.advanced-toggle__title,
.asset-option__title {
  color: $color-text-primary;
  font-weight: 700;
}

.section-title {
  display: block;
  font-size: $font-title-small;
  line-height: 48rpx;
}

.section-description,
.group-row__meta,
.advanced-toggle__meta {
  display: block;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.section-description {
  margin-top: $spacing-half;
}

.section-count {
  color: $color-primary-text;
  font-size: $font-title-small;
  font-weight: 750;
}

.editor-form,
.asset-panel {
  display: flex;
  margin-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-1-5;
}

.group-filter-row {
  display: flex;
  margin-top: $spacing-2;
  align-items: center;
  gap: $spacing-1-5;
}

.group-search {
  display: flex;
  min-height: 44px;
  min-width: 0;
  padding: 0 $spacing-1-5;
  flex: 1 1 auto;
  align-items: center;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-input;
}

.group-search__input {
  min-width: 0;
  min-height: 44px;
  flex: 1;
  color: $color-text-primary;
  font-size: $font-small;
}

.group-filter-chip {
  display: flex;
  min-height: 44px;
  margin: 0;
  padding: 0 $spacing-1-5;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-half;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
  background: $color-surface;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-pill;
}

.group-filter-chip::after {
  border: 0;
}

.group-filter-chip__ico {
  display: flex;
  width: 26rpx;
  height: 24rpx;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5rpx;
}

.group-filter-chip__bar {
  height: 4rpx;
  background: currentColor;
  border-radius: 2rpx;
}

.group-filter-chip__bar--wide { width: 26rpx; }
.group-filter-chip__bar--mid { width: 17rpx; }
.group-filter-chip__bar--narrow { width: 8rpx; }

.group-onboard { margin-top: $spacing-2; }
.group-onboard :deep(.app-state__action) {
  width: auto;
  min-width: 220rpx;
  padding: 0 $spacing-3;
}
.group-error-action { display: flex; padding: $spacing-1 0; }

/* 新建群组弹窗：与「新建楼栋」同一套底部面板 */
.group-create-sheet {
  position: fixed;
  z-index: 990;
  inset: 0;
}

.group-create-sheet__backdrop {
  position: absolute;
  inset: 0;
  background: rgba(35, 25, 22, 0.48);
}

.group-create-sheet__panel {
  position: absolute;
  right: 24rpx;
  bottom: calc(24rpx + constant(safe-area-inset-bottom));
  bottom: calc(24rpx + env(safe-area-inset-bottom));
  left: 24rpx;
  display: flex;
  max-height: 78vh;
  max-height: 78dvh;
  padding: 28rpx 26rpx 30rpx;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 30rpx;
  box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22);
}

.group-create-sheet__header {
  display: flex;
  min-height: 88rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.group-create-sheet__title {
  color: #2d2c2b;
  font-size: 42rpx;
  font-weight: 800;
  line-height: 1;
}

.group-create-sheet__close {
  display: flex;
  width: 88rpx;
  height: 88rpx;
  align-items: center;
  justify-content: center;
  color: #a3a3a3;
  font-size: 42rpx;
  border-radius: 50%;
  background: #f6f6f6;
}

.group-create-sheet__content {
  min-height: 0;
  margin-top: 18rpx;
  flex: 1 1 auto;
}

.group-create-sheet__form {
  display: flex;
  padding-bottom: 12rpx;
  flex-direction: column;
  gap: $spacing-3;
}

.group-create-sheet__footer {
  display: flex;
  flex: 0 0 auto;
  padding-top: 16rpx;
  align-items: center;
  justify-content: flex-end;
  gap: $spacing-1-5;
}

.group-create-sheet__footer :deep(.app-button) {
  flex: 0 0 auto;
  min-width: 176rpx;
}

.group-create-sheet__footer :deep(.app-button--primary) {
  color: #fff;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}

/* 配置群组：白色卡片分区，和楼栋页的卡片语言保持一致 */
.group-editor-sheet .group-create-sheet__panel {
  height: auto;
  max-height: 86vh;
  max-height: 86dvh;
  background: $color-surface-subtle;
}

.group-editor-scroll {
  min-height: 0;
  margin-top: 18rpx;
  flex: 1 1 auto;
}

.group-editor-card {
  margin-bottom: 16rpx;
  padding: 20rpx 22rpx;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.group-editor-card__title {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}

.group-overview {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12rpx;
}

.group-overview__item {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4rpx;
}

.group-overview__label {
  color: $color-text-muted;
  font-size: $font-caption;
}

.group-overview__value {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-invite-card__head,
.group-members__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12rpx;
}

.group-invite-card__label,
.group-members__title {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}

.group-invite-card__main {
  display: flex;
  margin-top: 10rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
}

.group-invite-card__code {
  min-width: 0;
  flex: 1;
  color: $color-text-primary;
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
  font-size: 48rpx;
  font-weight: 800;
  letter-spacing: 4rpx;
}

.group-invite-card__code--empty {
  font-size: 30rpx;
  letter-spacing: 0;
}

.group-invite-card__meta {
  display: block;
  margin-top: 4rpx;
  color: $color-text-muted;
  font-size: 21rpx;
  line-height: 32rpx;
}

.group-invite-card__copy {
  display: inline-flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: rgba(255, 140, 0, 0.1);
  border: 0;
  border-radius: $radius-md;
}

.group-invite-card__copy::after {
  border: 0;
}

.group-invite-card__copy:active {
  background: rgba(255, 140, 0, 0.16);
}

.group-invite-card__actions {
  display: flex;
  margin-top: 8rpx;
  align-items: center;
  gap: 20rpx;
}

.group-invite-card__action {
  min-height: $touch-min;
  margin: 0;
  padding: 0 28rpx;
  color: $color-primary-text;
  font-size: $font-body;
  font-weight: 700;
  line-height: $touch-min;
  background: $color-surface;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-pill;
}

.group-invite-card__action::after {
  border: 0;
}

.group-invite-card__action--muted {
  color: $color-text-muted;
  border-color: $color-border;
}

.group-members__head-end {
  display: flex;
  align-items: center;
  gap: 16rpx;
}

.group-members__count {
  color: $color-text-muted;
  font-size: $font-caption;
  font-variant-numeric: tabular-nums;
}

.group-members__all {
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  line-height: $touch-min;
  background: transparent;
  border: 0;
}

.group-members__all::after {
  border: 0;
}

.group-members__hint,
.group-members__error,
.group-member-row__meta,
.group-member-row__protected {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 34rpx;
}

.group-members__error {
  color: $color-error;
}

.group-members__list {
  display: flex;
  margin-top: 8rpx;
  flex-direction: column;
}

.group-member-row {
  display: flex;
  min-height: $touch-min;
  padding: $spacing-1 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  border-bottom: 1px solid $color-border-subtle;
}

.group-member-row:last-child {
  border-bottom: 0;
}

.group-member-row__copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2rpx;
}

.group-member-row__name {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 600;
}

.group-actions__row {
  display: flex;
  margin-top: 12rpx;
  flex-wrap: wrap;
  align-items: center;
  gap: 16rpx;
}

.group-more-actions-card {
  border-color: $color-border-subtle;
}

.group-reports-card .editor-action {
  border-top: 0;
}

.group-reports-card .editor-action__label {
  flex: 1;
}

.group-more-actions-card__title {
  margin-bottom: 8rpx;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 800;
}

.editor-action {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  align-items: center;
  justify-content: flex-start;
  text-align: left;
  background: transparent;
  border: 0;
  border-top: 1px solid $color-border-subtle;
}

.editor-action::after {
  border: 0;
}

.editor-action__label {
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 38rpx;
}

.editor-action--danger .editor-action__label {
  color: #c9363d;
}

.section-hint { margin-left: auto; color: $color-text-muted; font-size: $font-caption; }

.group-empty {
  display: flex;
  align-items: center;
}

.group-empty {
  min-height: $touch-min;
  margin-top: $spacing-2;
  padding: $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
  background: $color-surface-subtle;
  border-radius: $radius-control;
}

.group-more {
  margin-top: $spacing-2;
}

.group-row__meta {
  display: block;
  overflow: hidden;
  margin-top: 2rpx;
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 32rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-row__invite-meta,
.membership-row__invite-meta {
  display: block;
  margin-top: 2rpx;
  color: $color-text-muted;
  font-size: 21rpx;
  line-height: 30rpx;
}

.membership-row__sub {
  display: flex;
  min-width: 0;
  margin-top: 2rpx;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2rpx 6rpx;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 32rpx;
}

.membership-row__role {
  flex: 0 0 auto;
  color: $color-text-secondary;
  font-weight: 700;
}

.membership-row__scope {
  overflow: hidden;
  flex: 1 1 auto;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.group-more { display: block; padding: 16rpx 0; color: #c2410c; font-size: 25rpx; font-weight: 800; text-align: center; }
.group-row__title {
  font-size: $font-body-large;
  line-height: 42rpx;
}

.group-status {
  padding: $spacing-half $spacing-1;
  color: $color-success;
  font-size: $font-caption;
  background: $color-success-soft;
  border-radius: $radius-pill;
}

.group-status--muted {
  color: $color-text-secondary;
  background: $color-surface-subtle;
}

.group-row__actions {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: $spacing-1;
}

.policy-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-1-5;
}

.advanced-toggle,
.all-scope-toggle {
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1-5;
  text-align: left;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.advanced-toggle::after,
.all-scope-toggle::after {
  border: 0;
}

.advanced-toggle__action {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
}

.all-scope-toggle--selected {
  background: $color-primary-soft;
  border-color: $color-primary;
}

@media (max-width: 600px) {
  .policy-grid {
    grid-template-columns: 1fr;
  }
}

/* 段标题右侧只留数量，其余统计压成标题下的一行灰字（原来是三格统计卡，白占一屏） */
.section-meta { display: block; margin-top: 2rpx; color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.section-count { font-size: $font-small; font-weight: 700; color: $color-text-muted; font-variant-numeric: tabular-nums; }

.membership-row__invite {
  display: inline-flex;
  min-width: 0;
  max-width: 100%;
  flex: 0 1 auto;
  align-items: center;
  gap: 4rpx;
  padding: 2rpx 10rpx;
  overflow: hidden;
  color: $color-primary-text;
  font-weight: 700;
  background: $color-primary-soft;
  border-radius: $radius-md;
}

.membership-row__invite text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-invite-result__body {
  display: flex;
  padding: $spacing-3 0 $spacing-2;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.group-invite-result__name {
  color: $color-text-secondary;
  font-size: $font-small;
}

.group-invite-result__label {
  margin-top: $spacing-2;
  color: $color-text-muted;
  font-size: $font-caption;
}

.group-invite-result__code {
  margin-top: $spacing-1;
  color: $color-primary-text;
  font-size: 72rpx;
  font-weight: 800;
  letter-spacing: 12rpx;
  line-height: 1.2;
}

.group-invite-result__hint {
  margin-top: $spacing-2;
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}
</style>
