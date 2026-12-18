<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSearchSelect, {
  type AppSearchOption,
} from "@/components/base/AppSearchSelect.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import {
  buildSubjectSearchInput,
  createSubjectDraft,
  SUBJECT_CONTACT_LABEL_OPTIONS,
  SUBJECT_SEARCH_MODE_OPTIONS,
  subjectTypeLabel,
  validateSubjectDraft,
  validateUnbindReason,
  type SubjectDraft,
  type SubjectContactDraft,
  type SubjectDraftField,
  type SubjectSearchMode,
} from "@/pages/building/model";
import {
  searchSubjects,
  type SubjectSearchItemData,
} from "@/services/buildings";
import {
  bindShopSubject,
  unbindShopSubject,
  updateShopSubject,
  type ShopSubjectBindingData,
  type ShopSubjectRelationType,
} from "@/services/shops";
import { runtimeTokens } from "@/styles/tokens";

type OperationMode = "create" | "bind" | "role" | "unbind" | null;

const props = withDefaults(
  defineProps<{
    shopId: string;
    items: readonly ShopSubjectBindingData[];
    editable: boolean;
    title?: string;
    entryLabel?: string;
    hideHeading?: boolean;
    emptyHint?: string;
    relationOptions?: ReadonlyArray<AppSelectOption>;
    initialOperation?: "create" | "bind" | null;
    autoEditSingle?: boolean;
  }>(),
  {
    title: "主体关系",
    entryLabel: "",
    hideHeading: false,
    emptyHint: "",
    initialOperation: null,
    autoEditSingle: false,
  },
);

const emit = defineEmits<{ refresh: []; success: [message: string] }>();

const operationMode = ref<OperationMode>(null);
const activeBinding = ref<ShopSubjectBindingData | null>(null);
const operationLoading = ref(false);
const operationError = ref("");
const invalidField = ref<SubjectDraftField | "subjectId" | "reason" | null>(null);
const validationMessage = ref("");
const relationType = ref<ShopSubjectRelationType>("owner");
const primaryValue = ref("yes");
const roleDraft = reactive({ relationType: "owner" as ShopSubjectRelationType, primary: "yes" });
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

const DEFAULT_RELATION_OPTIONS: ReadonlyArray<AppSelectOption> = [
  { value: "owner", label: "业主" },
  { value: "tenant", label: "承租人" },
  { value: "operator", label: "经营者" },
  { value: "contact", label: "联系人" },
];
const relationOptions = computed<ReadonlyArray<AppSelectOption>>(
  () => props.relationOptions ?? DEFAULT_RELATION_OPTIONS,
);
const fixedRelation = computed(() => relationOptions.value.length === 1);
const createActionLabel = computed(() =>
  props.entryLabel ? `添加${props.entryLabel}` : "新建主体",
);
const primaryOptions: ReadonlyArray<AppSelectOption> = [
  { value: "yes", label: "主要" },
  { value: "no", label: "次要" },
];

const subjectFieldError = computed(() => (field: SubjectDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);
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
const primaryContact = computed(
  () => subjectDraft.contacts[0] as SubjectContactDraft,
);
const operationTitle = computed(() => {
  if (operationMode.value === "create") {
    return props.entryLabel ? `添加${props.entryLabel}` : "新建主体并绑定";
  }
  if (operationMode.value === "bind") return "绑定已有主体";
  if (operationMode.value === "role") return "调整主体关系";
  if (operationMode.value === "unbind") return "解除主体关系";
  return "";
});

function relationLabel(value: ShopSubjectRelationType): string {
  return relationOptions.value.find((item) => item.value === value)?.label ?? value;
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function resetValidation() {
  invalidField.value = null;
  validationMessage.value = "";
  operationError.value = "";
}

function replaceSubjectDraft(next: SubjectDraft) {
  subjectDraft.subjectType = next.subjectType;
  subjectDraft.individualName = next.individualName;
  subjectDraft.organizationName = next.organizationName;
  subjectDraft.creditCode = next.creditCode;
  subjectDraft.contacts = next.contacts;
  subjectDraft.note = next.note;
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

function defaultRelation(): ShopSubjectRelationType {
  return (relationOptions.value[0]?.value ?? "owner") as ShopSubjectRelationType;
}

function defaultPrimaryValue(): string {
  return props.items.some(
    (item) => item.relation_type === relationType.value && item.is_primary,
  )
    ? "no"
    : "yes";
}

function primaryValueForSubmit(): boolean {
  return primaryValue.value === "yes";
}

function openCreate() {
  closeOperation();
  replaceSubjectDraft(createSubjectDraft());
  relationType.value = defaultRelation();
  primaryValue.value = defaultPrimaryValue();
  operationMode.value = "create";
}

function openBind() {
  closeOperation();
  relationType.value = defaultRelation();
  primaryValue.value = defaultPrimaryValue();
  subjectSearchMode.value = "name";
  operationMode.value = "bind";
  void runSearch();
}

function openRole(binding: ShopSubjectBindingData) {
  if (fixedRelation.value) return;
  closeOperation();
  activeBinding.value = binding;
  roleDraft.relationType = binding.relation_type;
  roleDraft.primary = binding.is_primary ? "yes" : "no";
  operationMode.value = "role";
}

function openUnbind(binding: ShopSubjectBindingData) {
  closeOperation();
  activeBinding.value = binding;
  unbindReason.value = "";
  operationMode.value = "unbind";
}

onMounted(() => {
  if (!props.editable) return;
  if (props.initialOperation === "create") return openCreate();
  if (props.initialOperation === "bind") return openBind();
  const only = props.items.length === 1 ? props.items[0] : undefined;
  if (props.autoEditSingle && only) return openRole(only);
});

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
    if (
      existingSubjectId.value &&
      !result.items.some((item) => item.subject.subject_id === existingSubjectId.value)
    ) {
      existingSubjectId.value = "";
    }
  } catch (error) {
    subjectSearchResults.value = [];
    subjectSearchNextCursor.value = null;
    subjectSearchHasMore.value = false;
    subjectSearchSearched.value = true;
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
  emit("success", message);
  emit("refresh");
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
    await bindShopSubject(props.shopId, {
      subject: result.value,
      relation_type: relationType.value,
      is_primary: primaryValueForSubmit(),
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
    await bindShopSubject(props.shopId, {
      subject_id: existingSubjectId.value,
      relation_type: relationType.value,
      is_primary: primaryValueForSubmit(),
      source: "manual",
    });
    await finishMutation("已有主体已绑定");
  } catch (error) {
    operationError.value = errorText(error, "已有主体绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitRole() {
  const binding = activeBinding.value;
  if (!binding) return;
  const nextPrimary = roleDraft.primary === "yes";
  if (
    binding.relation_type === roleDraft.relationType &&
    binding.is_primary === nextPrimary
  ) {
    operationError.value = "关系类型和优先级没有变化";
    return;
  }
  operationLoading.value = true;
  operationError.value = "";
  try {
    await updateShopSubject(props.shopId, binding.binding_id, {
      version: binding.version,
      relation_type: roleDraft.relationType,
      is_primary: nextPrimary,
    });
    await finishMutation("主体关系已更新");
  } catch (error) {
    operationError.value = errorText(error, "主体关系更新失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

function confirmUnbind(name: string): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title: "确认解除关系",
      content: `将解除 ${name} 与当前商铺的有效关系，历史记录仍会保留。`,
      confirmText: "确认解除",
      confirmColor: runtimeTokens.colorDanger,
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
}

async function submitUnbind() {
  const binding = activeBinding.value;
  if (!binding) return;
  const result = validateUnbindReason(unbindReason.value);
  if (!result.ok) {
    invalidField.value = "reason";
    validationMessage.value = result.message;
    return;
  }
  if (!(await confirmUnbind(binding.subject.display_name))) return;
  operationLoading.value = true;
  operationError.value = "";
  try {
    await unbindShopSubject(props.shopId, binding.binding_id, {
      version: binding.version,
      reason: result.value,
    });
    await finishMutation("主体关系已解除");
  } catch (error) {
    operationError.value = errorText(error, "主体关系解除失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}
</script>

<template>
  <section
    class="shop-section"
    :class="{ 'shop-section--embedded': hideHeading }"
    aria-labelledby="shop-subjects-title"
  >
    <view
      v-if="!hideHeading || (editable && !operationMode)"
      class="shop-section__heading"
    >
      <view v-if="!hideHeading">
        <text id="shop-subjects-title" class="shop-section__title">{{ title }}</text>
        <text v-if="items.length" class="shop-section__summary">{{ items.length }} 个有效关系</text>
      </view>
      <view v-if="editable && !operationMode" class="shop-section__actions">
        <AppButton variant="secondary" :block="false" data-testid="create-shop-subject" @click="openCreate">
          {{ createActionLabel }}
        </AppButton>
        <AppButton variant="ghost" :block="false" data-testid="bind-existing-shop-subject" @click="openBind">
          绑定已有主体
        </AppButton>
      </view>
    </view>

    <text
      v-if="emptyHint && !items.length && !operationMode"
      class="shop-section__empty-hint"
    >{{ emptyHint }}</text>

    <AppNotice
      v-if="!editable"
      tone="info"
      title="主体关系只读"
      description="归档商铺或当前权限范围只允许查看脱敏关系。"
    />

    <view v-if="items.length" class="subject-list" role="list">
      <view
        v-for="binding in items"
        :key="binding.binding_id"
        class="subject-row"
        role="listitem"
        :data-testid="`shop-subject-row-${binding.subject.subject_id}`"
      >
        <view class="subject-row__main">
          <view class="subject-row__identity">
            <text class="subject-row__name">{{ binding.subject.display_name }}</text>
            <text class="subject-row__tag">{{ subjectTypeLabel(binding.subject.subject_type) }}</text>
            <text
              class="subject-row__tag subject-row__tag--relation"
              :class="{
                'subject-row__tag--owner': binding.relation_type === 'owner',
                'subject-row__tag--tenant': binding.relation_type === 'tenant',
              }"
            >
              {{ relationLabel(binding.relation_type) }}
            </text>
            <text v-if="!fixedRelation && binding.is_primary" class="subject-row__tag subject-row__tag--primary">主要</text>
          </view>
          <text class="subject-row__meta">
            {{
              binding.subject.contacts.length
                ? binding.subject.contacts.map((contact) => contact.display_value).join(" · ")
                : "未登记联系电话"
            }}
          </text>
          <text v-if="binding.subject.display_credit_code" class="subject-row__meta">
            信用代码 {{ binding.subject.display_credit_code }}
          </text>
        </view>
        <view v-if="editable" class="subject-row__actions">
          <AppButton v-if="!fixedRelation" variant="ghost" :block="false" @click="openRole(binding)">调整</AppButton>
          <AppButton
            variant="danger"
            :block="false"
            :data-testid="`unbind-shop-subject-${binding.subject.subject_id}`"
            @click="openUnbind(binding)"
          >
            解除
          </AppButton>
        </view>
      </view>
    </view>

    <view v-if="operationMode" class="operation-panel">
      <view class="operation-panel__heading">
        <view>
          <text class="operation-panel__title" data-testid="shop-subject-operation-title">{{ operationTitle }}</text>
          <text v-if="activeBinding" class="operation-panel__summary">
            {{ activeBinding.subject.display_name }} · {{ relationLabel(activeBinding.relation_type) }}
          </text>
        </view>
        <view
          class="operation-panel__cancel"
          :class="{ 'operation-panel__cancel--disabled': operationLoading }"
          role="button"
          aria-label="取消"
          data-testid="shop-subject-operation-cancel"
          @click="operationLoading ? undefined : closeOperation()"
        >
          取消
        </view>
      </view>

      <template v-if="operationMode === 'create'">
        <view class="subject-type-control">
          <text class="operation-panel__label">主体类型</text>
          <view class="subject-type-control__actions">
            <AppButton
              :variant="subjectDraft.subjectType === 'individual' ? 'primary' : 'secondary'"
              :block="false"
              :disabled="operationLoading"
              data-testid="shop-subject-type-individual"
              @click="subjectDraft.subjectType = 'individual'"
            >
              自然人
            </AppButton>
            <AppButton
              :variant="subjectDraft.subjectType === 'organization' ? 'primary' : 'secondary'"
              :block="false"
              :disabled="operationLoading"
              data-testid="shop-subject-type-organization"
              @click="subjectDraft.subjectType = 'organization'"
            >
              企业主体
            </AppButton>
          </view>
        </view>
        <AppFormField
          v-if="subjectDraft.subjectType === 'individual'"
          v-model="subjectDraft.individualName"
          label="姓名"
          placeholder="请输入姓名"
          :maxlength="80"
          :disabled="operationLoading"
          :error="subjectFieldError('individualName')"
          data-testid="shop-subject-name"
        />
        <template v-else>
          <AppFormField
            v-model="subjectDraft.organizationName"
            label="企业名称"
            placeholder="请输入营业执照上的完整名称"
            :maxlength="160"
            :disabled="operationLoading"
            :error="subjectFieldError('organizationName')"
            data-testid="shop-subject-organization-name"
          />
          <AppFormField
            v-model="subjectDraft.creditCode"
            label="统一社会信用代码"
            placeholder="18 位代码"
            :maxlength="24"
            :disabled="operationLoading"
            :error="subjectFieldError('creditCode')"
            data-testid="shop-subject-credit-code"
          />
        </template>
        <view class="operation-panel__grid">
          <AppFormField
            v-model="primaryContact.value"
            label="主电话"
            placeholder="手机号或带国家码电话，可选"
            :disabled="operationLoading"
            :error="subjectFieldError('contacts')"
            data-testid="shop-subject-phone"
          />
          <AppSelectField
            v-model="primaryContact.label"
            label="电话类型"
            :options="SUBJECT_CONTACT_LABEL_OPTIONS"
            :disabled="operationLoading"
          />
        </view>
      </template>

      <template v-if="operationMode === 'bind'">
        <AppSelectField
          v-model="subjectSearchMode"
          label="搜索方式"
          :options="SUBJECT_SEARCH_MODE_OPTIONS"
          :disabled="operationLoading"
        />
        <AppSearchSelect
          v-model:query="subjectSearchQuery"
          label="搜索当前小区主体"
          :placeholder="subjectSearchMode === 'name' ? '输入姓名或企业名称，可留空查看全部' : '输入完整精确值'"
          empty-text="没有可绑定的人"
          :results="searchOptions"
          :selected-id="existingSubjectId"
          :loading="subjectSearchLoading"
          :disabled="operationLoading"
          :searched="subjectSearchSearched"
          data-testid="shop-existing-subject-search"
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
        <text v-if="invalidField === 'subjectId'" class="operation-panel__error">{{ validationMessage }}</text>
      </template>

      <template v-if="(operationMode === 'create' || operationMode === 'bind') && !fixedRelation">
        <view class="operation-panel__grid">
          <AppSelectField v-model="relationType" label="身份" :options="relationOptions" :disabled="operationLoading" />
          <AppSelectField v-model="primaryValue" label="是否主要" :options="primaryOptions" :disabled="operationLoading" />
        </view>
      </template>

      <template v-if="operationMode === 'role'">
        <view class="operation-panel__grid">
          <AppSelectField v-model="roleDraft.relationType" label="身份" :options="relationOptions" :disabled="operationLoading" />
          <AppSelectField v-model="roleDraft.primary" label="是否主要" :options="primaryOptions" :disabled="operationLoading" />
        </view>
      </template>

      <template v-if="operationMode === 'unbind'">
        <AppNotice tone="warning" title="解除后保留历史" description="有效关系会转为停用，并记录结束时间和解除原因。" />
        <AppFormField
          v-model="unbindReason"
          label="解除原因"
          placeholder="至少填写 2 个字符"
          :maxlength="500"
          :disabled="operationLoading"
          :error="invalidField === 'reason' ? validationMessage : ''"
          data-testid="shop-subject-unbind-reason"
        />
      </template>

      <AppNotice v-if="operationError" tone="error" title="操作未完成" :description="operationError" />
      <AppButton
        :variant="operationMode === 'unbind' ? 'danger' : 'primary'"
        :loading="operationLoading"
        :disabled="operationLoading"
        data-testid="submit-shop-subject-operation"
        @click="
          operationMode === 'create'
            ? submitCreate()
            : operationMode === 'bind'
              ? submitExisting()
              : operationMode === 'role'
                ? submitRole()
                : submitUnbind()
        "
      >
        {{ operationMode === "unbind" ? "确认解除" : operationMode === "role" ? "保存关系" : operationMode === "bind" ? "绑定已有主体" : operationTitle }}
      </AppButton>
    </view>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.shop-section { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.shop-section--embedded { padding-top: 0; border-top: 0; }
.shop-section__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: $spacing-2; }
.shop-section__heading > view:first-child { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.shop-section__title, .operation-panel__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; line-height: 42rpx; }
.shop-section__summary, .operation-panel__summary, .operation-panel__help { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.shop-section__empty-hint { display: block; margin: $spacing-1 0; color: $color-text-secondary; font-size: $font-small; line-height: 38rpx; }
.shop-section__actions, .subject-row__actions, .subject-type-control__actions { display: flex; flex-wrap: wrap; gap: $spacing-1; }
.subject-list { border-top: 2rpx solid $color-border-subtle; }
.subject-row { display: flex; min-height: 120rpx; padding: $spacing-1-5 0; align-items: center; justify-content: space-between; gap: $spacing-2; border-bottom: 2rpx solid $color-border-subtle; }
.subject-row__main { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.subject-row__identity { display: flex; flex-wrap: wrap; align-items: center; gap: $spacing-1; }
.subject-row__name { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.subject-row__tag { padding: 2rpx $spacing-1; color: $color-text-secondary; font-size: $font-caption; background: $color-tag-neutral; border-radius: $radius-pill; }
.subject-row__tag--relation { color: $color-primary-text; background: $color-primary-soft; }
.subject-row__tag--owner { color: $color-primary-text; background: $color-primary-soft; }
.subject-row__tag--tenant { color: $color-success; background: $color-success-soft; }
.subject-row__tag--primary { color: $color-success; background: $color-success-soft; }
.subject-row__meta { color: $color-text-secondary; font-size: $font-small; line-height: 36rpx; }
.operation-panel { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-2; background: $color-surface-subtle; border: 2rpx solid $color-primary-border; border-radius: $radius-card; }
.operation-panel__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: $spacing-2; }
.operation-panel__heading > view:first-child { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.operation-panel__cancel {
  display: flex;
  flex: 0 0 auto;
  min-width: $touch-min;
  min-height: $touch-min;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
}
.operation-panel__cancel--disabled { color: $color-text-muted; pointer-events: none; }
.operation-panel__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-2; }
.operation-panel__label { color: $color-text-primary; font-size: $font-body; font-weight: 600; }
.operation-panel__error { color: $color-error; font-size: $font-small; line-height: 36rpx; }
.subject-type-control { display: flex; flex-direction: column; gap: $spacing-1; }

@media (max-width: 600px) {
  .shop-section__heading, .subject-row { align-items: stretch; flex-direction: column; }
  .shop-section__actions, .subject-row__actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .operation-panel__grid { grid-template-columns: 1fr; }
}

@media (max-width: 360px) {
  .shop-section__actions, .subject-row__actions, .subject-type-control__actions { display: grid; grid-template-columns: 1fr; }
}
</style>
