<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel, {
  type AppStateKind,
} from "@/components/base/AppStatePanel.vue";
import {
  createRoleDraft,
  groupPermissions,
  permissionRiskLabel,
  validateRoleDraft,
  type RoleEditorDraft,
  type RoleEditorMode,
} from "@/domain/roles/model";
import {
  createRole,
  deactivateRole,
  getRoleOverview,
  updateRole,
  type ManagedRole,
  type RoleOverview,
} from "@/services/roles";
import { runtimeTokens } from "@/styles/tokens";

type PageStatus = "loading" | "ready" | "error" | "no-permission" | "entitlement";

const emit = defineEmits<{
  changed: [];
}>();

const status = ref<PageStatus>("loading");
const overview = ref<RoleOverview | null>(null);
const errorMessage = ref("");
const operationError = ref("");
const versionConflict = ref(false);
const editorOpen = ref(false);
const editorMode = ref<RoleEditorMode>("create");
const editingRoleId = ref<string | null>(null);
const saving = ref(false);
const deactivating = ref(false);
const draft = reactive<RoleEditorDraft>({ name: "", permissions: {}, reason: "" });

const allRoles = computed(() => [
  ...(overview.value?.system_roles ?? []),
  ...(overview.value?.custom_roles ?? []),
]);
const permissionGroups = computed(() => groupPermissions(overview.value?.permissions ?? []));
const editingRole = computed(() =>
  allRoles.value.find((role) => role.role_id === editingRoleId.value),
);
const enabledPermissionCount = computed(
  () => Object.values(draft.permissions).filter(Boolean).length,
);
const isViewMode = computed(() => editorMode.value === "view");
const editorTitle = computed(() => {
  if (editorMode.value === "view") return "查看角色权限";
  if (editorMode.value === "edit") return "编辑自定义角色";
  return "新建自定义角色";
});
const visiblePermissionGroups = computed(() => {
  if (!isViewMode.value) return permissionGroups.value;
  return permissionGroups.value
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => draft.permissions[item.code]),
    }))
    .filter((group) => group.items.length > 0);
});

function readableError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function assignDraft(next: RoleEditorDraft) {
  draft.name = next.name;
  draft.reason = next.reason;
  draft.permissions = { ...next.permissions };
}

async function loadOverview() {
  status.value = "loading";
  errorMessage.value = "";
  try {
    overview.value = await getRoleOverview();
    status.value = "ready";
  } catch (error) {
    overview.value = null;
    if (error instanceof ApiClientError && error.code === "ENTITLEMENT_REQUIRED") {
      status.value = "entitlement";
    } else if (error instanceof ApiClientError && error.statusCode === 403) {
      status.value = "no-permission";
    } else {
      status.value = "error";
    }
    errorMessage.value = readableError(error, "角色权限加载失败，请稍后重试");
  }
}

const stateKind = computed<AppStateKind>(() => {
  if (status.value === "loading") return "loading";
  if (status.value === "entitlement" || status.value === "no-permission") {
    return "no-permission";
  }
  return "error";
});
const stateTitle = computed(() => {
  if (status.value === "loading") return "正在加载角色";
  if (status.value === "entitlement") return "专业版未包含";
  if (status.value === "no-permission") return "仅负责人可管理角色";
  return "角色权限加载失败";
});
const stateDescription = computed(() =>
  status.value === "entitlement"
    ? "当前套餐未开放自定义角色，系统角色仍可在成员管理中使用。"
    : errorMessage.value,
);

onMounted(loadOverview);
defineExpose({ reload: loadOverview });

function openCreate() {
  if (!overview.value) return;
  editorMode.value = "create";
  editingRoleId.value = null;
  versionConflict.value = false;
  operationError.value = "";
  assignDraft(createRoleDraft(overview.value.permissions));
  editorOpen.value = true;
}

function openView(role: ManagedRole) {
  if (!overview.value) return;
  editorMode.value = "view";
  editingRoleId.value = role.role_id;
  versionConflict.value = false;
  operationError.value = "";
  assignDraft(createRoleDraft(overview.value.permissions, role));
  editorOpen.value = true;
}

function openRole(role: ManagedRole) {
  if (role.can_edit) openEdit(role);
  else openView(role);
}

function openEdit(role: ManagedRole) {
  if (!overview.value || !role.can_edit) {
    openView(role);
    return;
  }
  editorMode.value = "edit";
  editingRoleId.value = role.role_id;
  versionConflict.value = false;
  operationError.value = "";
  assignDraft(createRoleDraft(overview.value.permissions, role));
  editorOpen.value = true;
}

function closeEditor() {
  if (saving.value || deactivating.value) return;
  editorOpen.value = false;
  operationError.value = "";
  versionConflict.value = false;
}

function togglePermission(code: string) {
  if (isViewMode.value) return;
  draft.permissions[code] = !draft.permissions[code];
}

async function saveRole() {
  if (!overview.value || saving.value) return;
  const validation = validateRoleDraft(draft, overview.value.permissions);
  if (!validation.ok) {
    operationError.value = validation.message;
    return;
  }

  saving.value = true;
  operationError.value = "";
  versionConflict.value = false;
  try {
    if (editorMode.value === "edit" && editingRole.value) {
      await updateRole(editingRole.value.role_id, {
        expected_version: editingRole.value.version,
        ...validation.data,
      });
    } else {
      await createRole(validation.data);
    }
    editorOpen.value = false;
    await loadOverview();
    emit("changed");
    uni.showToast({ title: editorMode.value === "edit" ? "角色已更新" : "角色已创建", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "角色保存失败，请稍后重试");
    versionConflict.value = error instanceof ApiClientError && error.code === "VERSION_CONFLICT";
  } finally {
    saving.value = false;
  }
}

async function handleDeactivate() {
  const role = editingRole.value;
  if (!role || deactivating.value) return;
  const reason = draft.reason.trim().replace(/\s+/g, " ");
  if (reason.length > 200) {
    operationError.value = "停用原因需为 2-200 个字";
    return;
  }
  const confirmation = await uni.showModal({
    title: "停用自定义角色",
    content: "停用后不能再分配给成员。已被有效成员使用的角色不会被停用。",
    confirmText: "确认停用",
    confirmColor: runtimeTokens.colorDanger,
  });
  if (!confirmation.confirm) return;

  deactivating.value = true;
  operationError.value = "";
  try {
    await deactivateRole(role.role_id, {
      expected_version: role.version,
      reason,
    });
    editorOpen.value = false;
    await loadOverview();
    emit("changed");
    uni.showToast({ title: "角色已停用", icon: "success" });
  } catch (error) {
    operationError.value = readableError(error, "角色停用失败，请稍后重试");
    versionConflict.value = error instanceof ApiClientError && error.code === "VERSION_CONFLICT";
  } finally {
    deactivating.value = false;
  }
}

async function reloadEditingRole() {
  const roleId = editingRoleId.value;
  if (!roleId) return;
  await loadOverview();
  const latest = allRoles.value.find((role) => role.role_id === roleId);
  if (latest) openEdit(latest);
}
</script>

<template>
  <view class="role-panel">
    <AppStatePanel
      v-if="status !== 'ready'"
      class="role-panel__state"
      :kind="stateKind"
      :title="stateTitle"
      :description="stateDescription"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadOverview"
    />
    <template v-else>
      <view class="role-toolbar">
      <view class="role-toolbar__copy">
        <text class="role-toolbar__title">岗位权限配置</text>
        <text class="role-toolbar__description">点击角色查看权限；自定义角色可直接勾选或取消。</text>
      </view>
      <AppButton :block="false" @click="openCreate()">
        新建角色
      </AppButton>
    </view>

    <AppNotice
      v-if="operationError && !editorOpen"
      tone="error"
      title="操作未完成"
      :description="operationError"
    />

    <view class="role-section">
      <view class="role-section__heading">
        <view>
          <text class="role-section__title">系统角色</text>
          <text class="role-section__description">平台维护权限定义，点击查看拥有的权限，不能改名和停用。</text>
        </view>
        <text class="role-section__count">{{ overview?.system_roles.length ?? 0 }}</text>
      </view>
      <view class="role-list">
        <view
          v-for="role in overview?.system_roles ?? []"
          :key="role.role_id"
          class="role-row role-row--clickable"
          role="button"
          :aria-label="`查看 ${role.name} 权限`"
          :data-testid="`role-row-${role.code.toLowerCase()}`"
          @click="openRole(role)"
        >
          <view class="role-row__copy">
            <view class="role-row__heading">
              <text class="role-row__name">{{ role.name }}</text>
              <text class="role-row__state">系统只读</text>
            </view>
            <text class="role-row__meta">权限 {{ role.permission_count }} 项，成员 {{ role.active_member_count }} 人</text>
            <text class="role-row__code">{{ role.code }}</text>
          </view>
          <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
        </view>
      </view>
    </view>

    <view v-if="(overview?.custom_roles.length ?? 0) > 0" class="role-section">
      <view class="role-section__heading">
        <view>
          <text class="role-section__title">自定义角色</text>
          <text class="role-section__description">点击角色查看权限；有管理能力的角色可直接勾选或取消。</text>
        </view>
        <text class="role-section__count">{{ overview?.custom_roles.length ?? 0 }}</text>
      </view>
      <view class="role-list">
        <view
          v-for="role in overview?.custom_roles ?? []"
          :key="role.role_id"
          class="role-row role-row--clickable"
          role="button"
          :aria-label="`查看 ${role.name} 权限`"
          :data-testid="`role-row-${role.code.toLowerCase()}`"
          @click="openRole(role)"
        >
          <view class="role-row__copy">
            <view class="role-row__heading">
              <text class="role-row__name">{{ role.name }}</text>
              <text v-if="role.active_member_count" class="role-row__state role-row__state--active">使用中</text>
              <text v-if="role.can_edit" class="role-row__state role-row__state--editable">可管理</text>
            </view>
            <text class="role-row__meta">权限 {{ role.permission_count }} 项，成员 {{ role.active_member_count }} 人</text>
            <text class="role-row__code">{{ role.code }}</text>
          </view>
          <AppIcon name="arrow-right" tone="muted" :size="18" decorative />
        </view>
      </view>
    </view>

    <view v-if="editorOpen" class="role-editor" data-testid="role-detail">
      <view class="role-editor__header">
        <view class="role-editor__header-copy">
          <text class="role-editor__title">{{ editorTitle }}</text>
          <text class="role-editor__description">
            {{
              isViewMode
                ? "系统角色权限只读；权限项来自平台定义。"
                : editorMode === "edit"
                  ? "权限变更会撤销使用该角色成员的当前物业会话。"
                  : "默认勾选全部权限，请按岗位职责取消不需要的权限。"
            }}
          </text>
        </view>
        <view
          class="role-editor__close"
          :class="{ 'role-editor__close--disabled': saving || deactivating }"
          role="button"
          aria-label="关闭角色详情"
          data-testid="role-editor-close"
          @click="saving || deactivating ? undefined : closeEditor()"
        >
          <AppIcon name="x-circle" tone="muted" :size="40" decorative />
        </view>
      </view>

      <view class="role-editor__form">
        <view v-if="isViewMode" class="role-view-identity">
          <text class="role-view-identity__name">{{ editingRole?.name }}</text>
          <text class="role-view-identity__code">{{ editingRole?.code }}</text>
        </view>
        <AppFormField
          v-else
          v-model="draft.name"
          label="角色名称"
          placeholder="例如：1号楼运营协管"
          :maxlength="80"
          :disabled="saving || deactivating"
        />

        <view class="role-permission-heading">
          <text class="role-permission-heading__title">权限（{{ enabledPermissionCount }} 项）</text>
          <text class="role-permission-heading__hint">{{ isViewMode ? "只读" : "点击勾选或取消" }}</text>
        </view>

        <view class="permission-groups">
          <view v-for="group in visiblePermissionGroups" :key="group.category" class="permission-group">
            <text class="permission-group__title">{{ group.category }}</text>
            <view class="permission-group__list">
              <view
                v-for="permission in group.items"
                :key="permission.code"
                class="permission-row"
                :class="{ 'permission-row--enabled': draft.permissions[permission.code] }"
                role="checkbox"
                :aria-checked="Boolean(draft.permissions[permission.code])"
                :aria-disabled="isViewMode || saving"
                @click="isViewMode || saving ? undefined : togglePermission(permission.code)"
              >
                <view class="permission-row__copy">
                  <view class="permission-row__heading">
                    <text class="permission-row__name">{{ permission.name }}</text>
                    <text class="permission-row__risk" :class="`permission-row__risk--${permission.risk_level}`">{{ permissionRiskLabel(permission.risk_level) }}</text>
                  </view>
                </view>
                <text class="permission-row__value">{{ draft.permissions[permission.code] ? '已允许' : '未允许' }}</text>
              </view>
            </view>
          </view>
          <text v-if="isViewMode && !visiblePermissionGroups.length" class="role-permission-empty">
            该角色暂无权限
          </text>
        </view>

        <AppFormField
          v-if="!isViewMode"
          v-model="draft.reason"
          label="变更原因（选填）"
          placeholder="例如：新增楼栋协作岗位"
          help="原因会进入审计记录，可留空。"
          :maxlength="200"
          :disabled="saving || deactivating"
        />
        <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
        <AppButton v-if="versionConflict" variant="secondary" :disabled="saving" @click="reloadEditingRole">
          刷新最新版本
        </AppButton>
        <view v-if="isViewMode" class="role-editor__actions role-editor__actions--single">
          <AppButton variant="secondary" @click="closeEditor">关闭</AppButton>
        </view>
        <view v-else class="role-editor__actions">
          <AppButton variant="secondary" :disabled="saving || deactivating" @click="closeEditor">取消</AppButton>
          <AppButton :loading="saving" :disabled="deactivating" @click="saveRole">保存角色</AppButton>
        </view>
        <AppButton
          v-if="editorMode === 'edit'"
          variant="danger"
          :loading="deactivating"
          :disabled="saving || !editingRole?.can_deactivate"
          @click="handleDeactivate"
        >
          {{ editingRole?.can_deactivate ? '停用此角色' : '请先调整引用成员' }}
        </AppButton>
      </view>
    </view>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.role-toolbar,
.role-section__heading,
.role-row,
.role-row__heading,
.role-row__actions,
.role-editor__header,
.permission-toggle,
.permission-row,
.permission-row__heading {
  display: flex;
}

.role-toolbar {
  min-height: $touch-min;
  padding: $spacing-1-5 0 $spacing-2;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.role-toolbar__copy,
.role-row__copy,
.role-editor__header-copy,
.role-editor__form,
.permission-toggle__copy,
.permission-groups,
.permission-group,
.permission-row__copy,
.role-empty {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.role-toolbar__copy,
.role-editor__header-copy,
.permission-toggle__copy,
.permission-row__copy {
  flex: 1;
  gap: $spacing-half;
}

.role-toolbar__title,
.role-section__title,
.role-editor__title,
.role-empty__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 48rpx;
}

.role-toolbar__description,
.role-section__description,
.role-editor__description,
.role-empty__description {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
}

.role-section {
  padding: $spacing-3 0;
  border-bottom: 2rpx solid $color-border;
}

.role-section__heading {
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.role-section__description {
  display: block;
  margin-top: $spacing-half;
}

.role-section__count {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-title-small;
  font-weight: 750;
}

.role-list {
  margin-top: $spacing-2;
  padding: 0 $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.role-row {
  min-height: 132rpx;
  padding: $spacing-1-5 0;
  align-items: center;
  gap: $spacing-1-5;
  border-bottom: 2rpx solid $color-border-subtle;
}

.role-row:last-child {
  border-bottom: 0;
}
.role-row--clickable {
  cursor: pointer;
}

.role-row--clickable:active {
  background: $color-surface-subtle;
}

.role-row__state--editable {
  color: $color-primary-text;
  background: $color-primary-soft;
}

.role-row__copy {
  flex: 1;
  gap: $spacing-half;
}

.role-row__heading,
.permission-row__heading {
  align-items: center;
  gap: $spacing-1;
}

.role-row__name,
.permission-row__name {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 42rpx;
}

.role-row__state,
.permission-row__risk {
  flex: 0 0 auto;
  padding: 4rpx 12rpx;
  color: $color-text-muted;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
}

.role-row__state--active {
  color: $color-success;
  background: $color-success-soft;
}

.role-row__meta,
.role-row__code,
.role-row__protected {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.role-row__code {
  color: $color-text-muted;
  font-size: $font-caption;
}

.role-row__actions {
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-half;
}

.role-empty {
  margin-top: $spacing-2;
  padding: $spacing-4 $spacing-3;
  align-items: center;
  gap: $spacing-1;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.role-empty :deep(.app-button) {
  margin-top: $spacing-1;
}

.role-editor {
  position: fixed;
  z-index: 40;
  right: 0;
  bottom: 0;
  left: 0;
  max-height: 60dvh;
  max-height: 84dvh;
  padding: $spacing-3;
  padding-bottom: calc($spacing-3 + constant(safe-area-inset-bottom));
  padding-bottom: calc($spacing-3 + env(safe-area-inset-bottom));
  overflow-y: auto;
  background: $color-surface;
  border-top: 2rpx solid $color-border;
  box-shadow: 0 -24rpx 64rpx rgba(20, 33, 61, 0.18);
}

.role-editor__header {
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.role-editor__close {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: $radius-pill;
}
.role-editor__close--disabled { opacity: 0.45; pointer-events: none; }

.role-editor__close::after,
.permission-toggle::after,
.permission-row::after {
  border: 0;
}

.role-editor__form {
  margin-top: $spacing-2;
  gap: $spacing-2;
}
.role-view-identity {
  display: flex;
  flex-direction: column;
  gap: 2rpx;
}

.role-view-identity__name {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
  line-height: 44rpx;
}

.role-view-identity__code {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 32rpx;
}

.role-permission-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: $spacing-1;
}

.role-permission-heading__title {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
}

.role-permission-heading__hint,
.role-permission-empty {
  color: $color-text-muted;
  font-size: $font-caption;
}

.permission-toggle {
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
  gap: $spacing-2;
}

.permission-group {
  gap: $spacing-1;
}

.permission-group__list {
  border-top: 2rpx solid $color-border;
}

.permission-row {
  width: 100%;
  min-height: 112rpx;
  margin: 0;
  padding: $spacing-1-5 $spacing-1;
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

.permission-row__risk--high {
  color: $color-error;
  background: $color-error-soft;
}

.permission-row__risk--medium {
  color: $color-warning;
  background: $color-warning-soft;
}

.permission-row__value {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: $font-small;
  font-weight: 700;
}

.permission-row--enabled .permission-row__value {
  color: $color-primary-text;
}

.role-editor__actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: $spacing-1;
}

.role-editor__actions--single {
  grid-template-columns: 1fr;
}

@media (max-width: 360px) {
  .role-toolbar,
  .role-row {
    align-items: stretch;
    flex-direction: column;
  }

  .role-toolbar :deep(.app-button) {
    width: 100%;
  }

  .role-row__actions {
    justify-content: flex-end;
  }

  .permission-row {
    align-items: flex-start;
    flex-direction: column;
  }
}

@media (min-width: 900px) {
  .role-editor {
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
</style>
