<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSearchSelect, { type AppSearchOption } from "@/components/base/AppSearchSelect.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import {
  buildSubjectSearchInput,
  createSubjectDraft,
  formatPhoneForDisplay,
  SUBJECT_CONTACT_LABEL_OPTIONS,
  SUBJECT_SEARCH_MODE_OPTIONS,
  subjectTypeLabel,
  validateSubjectDraft,
  validateOptionalUnbindReason,
  type SubjectContactDraft,
  type SubjectDraft,
  type SubjectDraftField,
  type SubjectSearchMode,
} from "@/pages/building/model";
import {
  bindParkingSubject,
  listParkingSubjects,
  unbindParkingSubject,
  type ParkingSubjectBindingData,
  type ParkingSubjectRelationType,
} from "@/services/parking";
import { searchSubjects, type SubjectSearchItemData } from "@/services/buildings";
import { roomMarkColor, roomMarkLabel, type RoomMarkCode } from "@/domain/people/room-marks";
import { useScopeStore } from "@/stores/scope";
import { loadParkingSubjectMarks } from "./subject-marks";

type OperationMode = "create" | "bind" | "sensitive" | "unbind" | null;

const props = defineProps<{
  ledgerId: string;
  spaceId: string;
  items: readonly ParkingSubjectBindingData[];
  editable: boolean;
}>();

const emit = defineEmits<{ refresh: []; success: [message: string] }>();
const scopeStore = useScopeStore();

const operationMode = ref<OperationMode>(null);
const activeBinding = ref<ParkingSubjectBindingData | null>(null);
const operationLoading = ref(false);
const loadingBindingId = ref("");
const operationError = ref("");
const listOpen = ref(false);
const invalidField = ref<SubjectDraftField | "subjectId" | "reason" | null>(null);
const validationMessage = ref("");
const relationType = ref<ParkingSubjectRelationType>("owner");
const primaryValue = ref("yes");
const unbindReason = ref("");
const subjectDraft = reactive<SubjectDraft>(createSubjectDraft());
const existingSubjectId = ref("");
const subjectSearchMode = ref<SubjectSearchMode>("name");
const subjectSearchQuery = ref("");
const subjectSearchLoading = ref(false);
const subjectSearchLoadingMore = ref(false);
const subjectSearchSearched = ref(false);
const subjectSearchResults = ref<SubjectSearchItemData[]>([]);
const subjectSearchNextCursor = ref<string | null>(null);
const subjectSearchHasMore = ref(false);
const markCodesByBinding = ref<Record<string, RoomMarkCode[]>>({});

const relationOptions: ReadonlyArray<AppSelectOption> = [
  { value: "owner", label: "业主" },
  { value: "tenant", label: "承租人" },
  { value: "user", label: "使用人" },
  { value: "contact", label: "联系人" },
];
const primaryOptions: ReadonlyArray<AppSelectOption> = [
  { value: "yes", label: "主要关系" },
  { value: "no", label: "普通关系" },
];
const subjectFieldError = computed(() => (field: SubjectDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);
const primaryContact = computed(() => subjectDraft.contacts[0] as SubjectContactDraft);
const searchOptions = computed<AppSearchOption[]>(() => {
  const boundIds = new Set(props.items.map((item) => item.subject.subject_id));
  return subjectSearchResults.value
    .filter((item) => !boundIds.has(item.subject.subject_id))
    .map((item) => ({
      id: item.subject.subject_id,
      title: item.subject.display_name,
      description: item.subject.contacts.length
        ? item.subject.contacts.map((contact) => contact.display_value).join(" · ")
        : "未登记联系电话",
      meta: item.asset_labels.length ? item.asset_labels.join("；") : "当前小区已有主体",
    }));
});
const operationTitle = computed(() => {
  if (operationMode.value === "create") return `添加${relationActionLabel(relationType.value)}`;
  if (operationMode.value === "bind") return "绑定已有主体";
  if (operationMode.value === "sensitive") return "敏感资料";
  if (operationMode.value === "unbind") return "解除主体关系";
  return "";
});

function relationActionLabel(value: ParkingSubjectRelationType): string {
  return {
    owner: "业主信息",
    tenant: "租户信息",
    user: "使用人信息",
    contact: "联系人信息",
  }[value];
}

watch(relationType, (value) => {
  if (value === "contact") primaryValue.value = "no";
});

watch(
  [() => props.items, () => scopeStore.hasPermission("room_feature.read")],
  async ([items, readable]) => {
    markCodesByBinding.value = await loadParkingSubjectMarks(items, readable);
  },
  { immediate: true },
);

function relationLabel(value: ParkingSubjectRelationType): string {
  return relationOptions.find((item) => item.value === value)?.label ?? value;
}

function marksFor(binding: ParkingSubjectBindingData): RoomMarkCode[] {
  return markCodesByBinding.value[binding.binding_id] ?? [];
}

function markStyle(code: RoomMarkCode) {
  const color = roomMarkColor(code);
  return { color, borderColor: color };
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function replaceSubjectDraft(next: SubjectDraft) {
  subjectDraft.subjectType = next.subjectType;
  subjectDraft.individualName = next.individualName;
  subjectDraft.organizationName = next.organizationName;
  subjectDraft.creditCode = next.creditCode;
  subjectDraft.contacts = next.contacts;
  subjectDraft.note = next.note;
}

function resetValidation() {
  invalidField.value = null;
  validationMessage.value = "";
  operationError.value = "";
}

function closeOperation() {
  operationMode.value = null;
  activeBinding.value = null;
  existingSubjectId.value = "";
  subjectSearchQuery.value = "";
  subjectSearchResults.value = [];
  subjectSearchNextCursor.value = null;
  subjectSearchHasMore.value = false;
  subjectSearchSearched.value = false;
  resetValidation();
}

function subjectInitial(binding: ParkingSubjectBindingData): string {
  return binding.subject.display_name.trim().slice(0, 1) || "人";
}

function openCreate(initialRelationType: ParkingSubjectRelationType = "owner") {
  closeOperation();
  replaceSubjectDraft(createSubjectDraft());
  relationType.value = initialRelationType;
  primaryValue.value = props.items.some((item) => item.is_primary) ? "no" : "yes";
  operationMode.value = "create";
}

defineExpose({ openCreate });

function openBind() {
  closeOperation();
  relationType.value = "contact";
  primaryValue.value = "no";
  subjectSearchMode.value = "name";
  operationMode.value = "bind";
  void runSearch();
}

async function openSensitive(binding: ParkingSubjectBindingData) {
  if (loadingBindingId.value || operationLoading.value) return;
  loadingBindingId.value = binding.binding_id;
  operationError.value = "";
  try {
    const data = await listParkingSubjects(props.ledgerId, props.spaceId, true);
    const sensitive = data.items.find((item) => item.binding_id === binding.binding_id);
    if (!sensitive) throw new Error("subject missing");
    activeBinding.value = sensitive;
    operationMode.value = "sensitive";
  } catch (error) {
    operationError.value = errorText(error, "完整主体资料加载失败，请稍后重试");
  } finally {
    loadingBindingId.value = "";
  }
}

function openUnbind(binding: ParkingSubjectBindingData) {
  closeOperation();
  activeBinding.value = binding;
  unbindReason.value = "";
  operationMode.value = "unbind";
}

async function runSearch() {
  const input = buildSubjectSearchInput(subjectSearchMode.value, subjectSearchQuery.value);
  if (!input.ok) {
    operationError.value = input.message;
    subjectSearchResults.value = [];
    subjectSearchNextCursor.value = null;
    subjectSearchHasMore.value = false;
    subjectSearchSearched.value = true;
    return;
  }
  subjectSearchLoading.value = true;
  operationError.value = "";
  try {
    const result = await searchSubjects(input.value);
    subjectSearchResults.value = result.items;
    subjectSearchNextCursor.value = result.next_cursor;
    subjectSearchHasMore.value = result.has_more;
    subjectSearchSearched.value = true;
  } catch (error) {
    operationError.value = errorText(error, "主体搜索失败，请稍后重试");
  } finally {
    subjectSearchLoading.value = false;
  }
}

async function loadMoreSubjects() {
  if (!subjectSearchHasMore.value || !subjectSearchNextCursor.value) return;
  const input = buildSubjectSearchInput(subjectSearchMode.value, subjectSearchQuery.value);
  if (!input.ok) return;
  subjectSearchLoadingMore.value = true;
  operationError.value = "";
  try {
    const result = await searchSubjects({
      ...input.value,
      cursor: subjectSearchNextCursor.value,
    });
    const merged = [...subjectSearchResults.value, ...result.items].slice(0, 100);
    subjectSearchResults.value = merged;
    subjectSearchNextCursor.value = result.next_cursor;
    subjectSearchHasMore.value = result.has_more && merged.length < 100;
  } catch (error) {
    operationError.value = errorText(error, "更多主体加载失败，请重试");
  } finally {
    subjectSearchLoadingMore.value = false;
  }
}

async function finishMutation(message: string) {
  closeOperation();
  listOpen.value = true;
  emit("success", message);
  emit("refresh");
}

function toggleList() {
  listOpen.value = !listOpen.value;
}

async function submitCreate() {
  resetValidation();
  const result = validateSubjectDraft(subjectDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindParkingSubject(props.ledgerId, props.spaceId, {
      subject: result.value,
      relation_type: relationType.value,
      is_primary: relationType.value !== "contact" && primaryValue.value === "yes",
      source: "manual",
    });
    await finishMutation("主体已创建并绑定");
  } catch (error) {
    operationError.value = errorText(error, "主体绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitExisting() {
  resetValidation();
  if (!existingSubjectId.value) {
    invalidField.value = "subjectId";
    validationMessage.value = "请选择要绑定的主体";
    return;
  }
  operationLoading.value = true;
  try {
    await bindParkingSubject(props.ledgerId, props.spaceId, {
      subject_id: existingSubjectId.value,
      relation_type: relationType.value,
      is_primary: relationType.value !== "contact" && primaryValue.value === "yes",
      source: "manual",
    });
    await finishMutation("已有主体已绑定");
  } catch (error) {
    operationError.value = errorText(error, "已有主体绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitUnbind() {
  if (!activeBinding.value) return;
  const result = validateOptionalUnbindReason(unbindReason.value);
  if (!result.ok) {
    invalidField.value = "reason";
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await unbindParkingSubject(
      props.ledgerId,
      props.spaceId,
      activeBinding.value.binding_id,
      { version: activeBinding.value.version, reason: result.value },
    );
    await finishMutation("主体关系已解除");
  } catch (error) {
    operationError.value = errorText(error, "主体关系解除失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}
</script>

<template>
  <section class="parking-relation" aria-labelledby="parking-subject-title">
    <view class="parking-relation__card">
      <view class="parking-relation__heading">
        <text id="parking-subject-title" class="parking-relation__title">车位主体</text>
        <text v-if="items.length" class="parking-relation__count">共 {{ items.length }} 人</text>
      </view>
      <view v-if="!items.length" class="parking-relation__empty">
        <text class="parking-relation__empty-text">尚未登记主体，车位当前按空位口径展示。</text>
      </view>

      <view v-if="items.length" class="parking-relation__list" role="list">
        <view v-for="binding in items" :key="binding.binding_id" class="relation-row" role="listitem">
          <view class="relation-row__avatar">{{ subjectInitial(binding) }}</view>
          <view class="relation-row__main">
            <view class="relation-row__identity">
              <text class="relation-row__name">{{ binding.subject.display_name }}</text>
              <text class="relation-row__tag">{{ subjectTypeLabel(binding.subject.subject_type) }}</text>
              <text class="relation-row__tag relation-row__tag--primary">
                {{ binding.is_primary ? "主要" : relationLabel(binding.relation_type) }}
              </text>
              <text
                v-for="code in marksFor(binding)"
                :key="code"
                class="relation-row__tag relation-row__tag--mark"
                :style="markStyle(code)"
              >{{ roomMarkLabel(code) }}</text>
            </view>
            <text class="relation-row__meta">
              {{ relationLabel(binding.relation_type) }} ·
              {{ binding.subject.contacts[0]?.display_value || "未登记联系电话" }}
            </text>
          </view>
          <view v-if="editable" class="parking-relation__actions">
            <AppButton variant="danger" :block="false" @click="openUnbind(binding)">解除</AppButton>
          </view>
        </view>
      </view>
    </view>

    <view v-if="editable" class="parking-relation__card parking-relation__extra">
      <text class="parking-relation__extra-title">补充动作</text>
      <view class="relation-action" role="button" data-testid="parking-subject-add-owner" @click="openCreate('owner')">
        <view class="relation-action__copy">
          <text class="relation-action__title">添加业主信息</text>
        </view>
        <text class="relation-action__chev">›</text>
      </view>
      <view class="relation-action" role="button" data-testid="parking-subject-add-tenant" @click="openCreate('tenant')">
        <view class="relation-action__copy">
          <text class="relation-action__title">添加租户信息</text>
        </view>
        <text class="relation-action__chev">›</text>
      </view>
      <view class="relation-action" role="button" data-testid="parking-subject-bind" @click="openBind">
        <view class="relation-action__copy">
          <text class="relation-action__title">绑定已有主体</text>
        </view>
        <text class="relation-action__chev">›</text>
      </view>
    </view>

    <view
      v-if="operationMode"
      class="subject-operation-sheet"
      role="dialog"
      aria-modal="true"
      :aria-label="operationTitle"
      data-testid="parking-subject-operation-sheet"
    >
      <view class="subject-operation-sheet__backdrop" @click="closeOperation" @touchmove.stop />
      <view class="subject-operation-sheet__panel">
        <view class="subject-operation-sheet__header">
          <view class="subject-operation-sheet__heading">
            <text class="subject-operation-sheet__title">{{ operationTitle }}</text>
            <text v-if="activeBinding" class="subject-operation-sheet__summary">
              {{ activeBinding.subject.display_name }} · {{ relationLabel(activeBinding.relation_type) }}
            </text>
          </view>
          <view class="subject-operation-sheet__close" role="button" aria-label="关闭" @click="closeOperation">×</view>
        </view>
        <scroll-view class="subject-operation-sheet__content" scroll-y :show-scrollbar="false">
          <view class="operation-panel">
            <template v-if="operationMode === 'create'">
              <view class="operation-grid operation-grid--type-name">
                <AppSelectField v-model="subjectDraft.subjectType" label="主体类型" :options="[{ value: 'individual', label: '自然人' }, { value: 'organization', label: '企业/机构' }]" />
                <AppFormField
                  v-if="subjectDraft.subjectType === 'individual'"
                  v-model="subjectDraft.individualName"
                  label="姓名"
                  :error="subjectFieldError('individualName')"
                />
                <AppFormField
                  v-else
                  v-model="subjectDraft.organizationName"
                  label="企业/机构名称"
                  :error="subjectFieldError('organizationName')"
                />
              </view>
              <AppFormField
                v-if="subjectDraft.subjectType === 'organization'"
                v-model="subjectDraft.creditCode"
                label="统一社会信用代码"
                :error="subjectFieldError('creditCode')"
              />
              <view class="operation-grid operation-grid--phone-tag">
                <AppFormField
                  v-model="primaryContact.value"
                  label="联系电话"
                  placeholder="可留空；如 13800001234"
                  input-type="number"
                  :maxlength="11"
                  :error="subjectFieldError('contacts')"
                />
                <AppSelectField v-model="primaryContact.label" label="电话标签" :options="SUBJECT_CONTACT_LABEL_OPTIONS" />
              </view>
              <AppFormField v-model="subjectDraft.note" label="内部备注" :maxlength="500" :error="subjectFieldError('note')" />
            </template>

            <template v-else-if="operationMode === 'bind'">
              <AppSelectField v-model="subjectSearchMode" label="搜索方式" :options="SUBJECT_SEARCH_MODE_OPTIONS" />
              <AppSearchSelect
                v-model:query="subjectSearchQuery"
                label="搜索当前小区主体"
                placeholder="按选择方式输入；名称可留空查看最近主体"
                :results="searchOptions"
                :selected-id="existingSubjectId"
                :loading="subjectSearchLoading"
                :searched="subjectSearchSearched"
                @search="runSearch"
                @select="existingSubjectId = $event"
              />
              <AppButton
                v-if="subjectSearchHasMore"
                variant="secondary"
                :loading="subjectSearchLoadingMore"
                :disabled="operationLoading"
                @click="loadMoreSubjects"
              >加载更多主体</AppButton>
              <AppNotice v-if="invalidField === 'subjectId'" tone="error" title="请选择主体" :description="validationMessage" />
            </template>

            <template v-if="operationMode === 'create' || operationMode === 'bind'">
              <view class="operation-grid">
                <AppSelectField v-model="relationType" label="关系类型" :options="relationOptions" />
                <AppSelectField
                  v-model="primaryValue"
                  label="使用优先级"
                  :options="primaryOptions"
                  :disabled="relationType === 'contact'"
                />
              </view>
            </template>

            <template v-else-if="operationMode === 'sensitive'">
              <AppNotice tone="warning" title="正在查看敏感资料" description="完整联系方式和内部备注只在本次显式操作中显示。" />
              <view class="sensitive-card">
                <text>{{ activeBinding?.subject.display_name }}</text>
                <text v-for="contact in activeBinding?.subject.contacts" :key="contact.contact_id">
                  {{ formatPhoneForDisplay(contact.full_value || contact.display_value) }}
                </text>
                <text v-if="activeBinding?.subject.note">备注：{{ activeBinding.subject.note }}</text>
              </view>
            </template>

            <template v-else-if="operationMode === 'unbind'">
              <AppNotice tone="warning" title="解除后保留历史" description="若解除最后一个主要主体和主要车辆，车位会自动回到空位。" />
              <AppFormField v-model="unbindReason" label="解除原因（选填）" placeholder="可选，例如：租户退租" :error="invalidField === 'reason' ? validationMessage : ''" />
            </template>

            <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
          </view>
        </scroll-view>
        <view class="subject-operation-sheet__footer">
          <AppButton variant="secondary" :block="false" :disabled="operationLoading" @click="closeOperation">取消</AppButton>
          <AppButton
            v-if="operationMode !== 'sensitive'"
            :variant="operationMode === 'unbind' ? 'danger' : 'primary'"
            :block="false"
            :loading="operationLoading"
            @click="operationMode === 'create' ? submitCreate() : operationMode === 'bind' ? submitExisting() : submitUnbind()"
          >{{ operationMode === 'create' ? operationTitle : operationMode === 'bind' ? '绑定已有主体' : '确认解除关系' }}</AppButton>
        </view>
      </view>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.parking-relation { display: flex; flex-direction: column; }
.parking-relation__card { margin-bottom: 18rpx; padding: 20rpx 24rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.parking-relation__heading, .relation-row, .relation-row__identity, .parking-relation__actions { display: flex; align-items: center; }
.parking-relation__heading, .relation-row { justify-content: space-between; gap: $spacing-2; }
.parking-relation__heading > view:first-child, .relation-row__main { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.parking-relation__title, .relation-row__name { color: $color-text-primary; font-size: $font-body-large; font-weight: 750; }
.parking-relation__summary, .relation-row__meta { display: block; margin: 4rpx 0 10rpx; color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.parking-relation__count { padding: 4rpx 16rpx; color: $color-primary-text; font-size: $font-caption; font-weight: 700; background: $color-primary-soft; border-radius: $radius-pill; }
.parking-relation__extra { display: flex; flex-direction: column; }
.parking-relation__extra-title { margin-bottom: 8rpx; color: $color-text-primary; font-size: $font-title-small; font-weight: 750; }
.relation-action { display: flex; min-height: 96rpx; padding: $spacing-1-5 0; align-items: center; justify-content: space-between; gap: $spacing-1; }
.relation-action + .relation-action { border-top: 2rpx solid $color-border-subtle; }
.relation-action__copy { display: flex; min-width: 0; flex-direction: column; gap: 2rpx; }
.relation-action__title { color: $color-text-primary; font-size: $font-body; font-weight: 700; }
.relation-action__chev { color: $color-text-faint; font-size: 32rpx; }
.relation-row__avatar { display: flex; width: 64rpx; height: 64rpx; flex: 0 0 auto; align-items: center; justify-content: center; color: $color-primary-text; font-size: $font-body; font-weight: 800; background: $color-primary-soft; border-radius: 50%; }
/* 空态只保留一行标题，不再放灰色说明 */
.parking-relation__empty { display: flex; padding: 20rpx; flex-direction: column; gap: 6rpx; background: $color-surface-subtle; border: 2rpx dashed $color-border; border-radius: $radius-control; }
.parking-relation__empty-text { color: $color-text-secondary; font-size: $font-small; font-weight: 700; }
.parking-relation__empty-link { color: #c2410c; font-size: 25rpx; font-weight: 800; line-height: 44rpx; white-space: nowrap; }

.parking-relation__actions, .relation-row__identity { flex-wrap: wrap; gap: $spacing-1; }
.relation-chip { display: inline-flex; min-height: 48rpx; padding: 4rpx 18rpx; align-items: center; color: $color-primary; font-size: 22rpx; font-weight: 650; background: $color-primary-soft; border: 1rpx solid $color-primary-border; border-radius: $radius-pill; }
.relation-chip--ghost { color: $color-text-secondary; background: $color-surface-subtle; border-color: $color-border; }
.relation-chip--active { color: $color-primary; background: $color-primary-soft; border-color: $color-primary-border; }
.parking-relation__list { border-top: 2rpx solid $color-border-subtle; }
.relation-row { min-height: 108rpx; padding: $spacing-1-5 0; border-bottom: 2rpx solid $color-border-subtle; }
.relation-row__tag { padding: 4rpx 10rpx; color: $color-text-secondary; font-size: $font-caption; background: $color-tag-neutral; border-radius: $radius-sm; }
.relation-row__tag--primary { color: $color-primary-text; background: $color-primary-soft; }
.relation-row__tag--mark { background: $color-surface; border: 1rpx solid currentColor; }

.subject-operation-sheet { position: fixed; z-index: 1200; inset: 0; }
.subject-operation-sheet__backdrop { position: absolute; inset: 0; background: rgba(35, 25, 22, 0.48); }
.subject-operation-sheet__panel { position: absolute; right: 24rpx; bottom: calc(24rpx + constant(safe-area-inset-bottom)); bottom: calc(24rpx + env(safe-area-inset-bottom)); left: 24rpx; display: flex; height: 82vh; height: 82dvh; max-height: 82vh; max-height: 82dvh; padding: 28rpx 26rpx 30rpx; flex-direction: column; overflow: hidden; background: #fff; border-radius: 30rpx; box-shadow: 0 16rpx 60rpx rgba(35, 25, 22, 0.22); }
.subject-operation-sheet__header { display: flex; min-height: 88rpx; flex: 0 0 auto; align-items: flex-start; justify-content: space-between; gap: 12rpx; }
.subject-operation-sheet__heading { display: flex; min-width: 0; flex-direction: column; gap: 6rpx; }
.subject-operation-sheet__title { color: #2d2c2b; font-size: 42rpx; font-weight: 800; }
.subject-operation-sheet__summary { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.subject-operation-sheet__close { display: flex; width: 56rpx; height: 56rpx; flex: 0 0 auto; align-items: center; justify-content: center; color: #9c7d73; font-size: 36rpx; line-height: 1; background: #f3efec; border-radius: 50%; }
.subject-operation-sheet__content { height: calc(82vh - 240rpx); min-height: 0; margin-top: 18rpx; flex: 1 1 auto; }
.subject-operation-sheet__footer { display: flex; flex: 0 0 auto; padding-top: 16rpx; align-items: center; justify-content: flex-end; gap: $spacing-1-5; }
.subject-operation-sheet__footer :deep(.app-button) { flex: 0 0 auto; min-width: 176rpx; }
.operation-panel { display: flex; flex-direction: column; gap: $spacing-1-5; }
.operation-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; }
.operation-grid--type-name { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); }
.operation-grid--phone-tag { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); }
.operation-panel :deep(.app-field),
.operation-panel :deep(.app-select) { gap: 6rpx; margin: 0 0 14rpx; }
.operation-panel :deep(.app-field__label),
.operation-panel :deep(.app-select__label) { font-size: 22rpx; line-height: 30rpx; }
.sensitive-card { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-half; font-size: $font-small; background: $color-warning-soft; border: 2rpx solid $color-warning; border-radius: $radius-md; }
@media (max-width: 380px) {
  .subject-operation-sheet__panel { right: 14rpx; left: 14rpx; padding-right: 20rpx; padding-left: 20rpx; }
}

/* 窄屏不再把整行竖起来：新形态是「头像 + 姓名/电话 + 行尾动作」一行放得下，
   竖排会让头像单独占一行、解除拉满整宽，和设计稿差得远。 */
@media (max-width: 520px) {
  .relation-row { align-items: center; flex-direction: row; }
  .parking-relation__actions { justify-content: flex-end; }
}

@media (max-width: 360px) { .operation-grid { grid-template-columns: 1fr; } }
</style>
