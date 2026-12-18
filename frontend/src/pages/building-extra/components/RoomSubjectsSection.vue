<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSearchSelect, {
  type AppSearchOption,
} from "@/components/base/AppSearchSelect.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  buildUpdateSubjectInput,
  buildSubjectSearchInput,
  createSubjectDraft,
  normalizeIdCard,
  SUBJECT_CONTACT_LABEL_OPTIONS,
  SUBJECT_RELATION_OPTIONS,
  SUBJECT_SEARCH_MODE_OPTIONS,
  subjectRelationLabel,
  subjectTypeLabel,
  validateExistingSubjectBinding,
  validateSubjectDraft,
  validateUnbindReason,
  type SubjectDraft,
  type SubjectDraftField,
  type SubjectSearchMode,
} from "@/pages/building/model";
import {
  bindRoomSubject,
  getSubject,
  listRoomSubjects,
  searchSubjects,
  unbindRoomSubject,
  updateSubject,
  updateRoomSubjectBinding,
  type RoomSubjectBindingData,
  type RoomSubjectRelationType,
  type SubjectSearchItemData,
} from "@/services/buildings";

type SubjectsStatus = "loading" | "ready" | "empty" | "error" | "no-permission";
type OperationMode = "create" | "bind" | "edit" | "role" | "unbind" | null;

const props = defineProps<{
  roomId: string;
  editable: boolean;
}>();

const status = ref<SubjectsStatus>("loading");
const items = ref<RoomSubjectBindingData[]>([]);
const listError = ref("");
const operationMode = ref<OperationMode>(null);
const activeBinding = ref<RoomSubjectBindingData | null>(null);
const loadingBindingId = ref("");
const operationLoading = ref(false);
const operationError = ref("");
const invalidField = ref<SubjectDraftField | "subjectId" | "reason" | null>(null);
const validationMessage = ref("");
const relationType = ref<RoomSubjectRelationType>("co_owner");
const roleDraft = ref<RoomSubjectRelationType>("co_owner");
const unbindReason = ref("");
const existingSubjectDraft = reactive({
  subjectId: "",
  relationType: "contact" as RoomSubjectRelationType,
});
const subjectSearchMode = ref<SubjectSearchMode>("name");
const subjectSearchQuery = ref("");
const subjectSearchLoading = ref(false);
const subjectSearchLoadingMore = ref(false);
const subjectSearchSearched = ref(false);
const subjectSearchResults = ref<SubjectSearchItemData[]>([]);
const subjectSearchNextCursor = ref<string | null>(null);
const subjectSearchHasMore = ref(false);
const subjectDraft = reactive<SubjectDraft>(createSubjectDraft());
let subjectSearchTimer: ReturnType<typeof setTimeout> | null = null;
let subjectSearchSequence = 0;

const hasPrimaryOwner = computed(() =>
  items.value.some((item) => item.relation_type === "primary_owner"),
);
const operationTitle = computed(() => {
  if (operationMode.value === "create") return "新建主体并绑定";
  if (operationMode.value === "bind") return "绑定已有主体";
  if (operationMode.value === "edit") return "查看并编辑完整资料";
  if (operationMode.value === "role") return "调整户号角色";
  if (operationMode.value === "unbind") return "解除主体关系";
  return "";
});
const subjectFieldError = computed(() => (field: SubjectDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);

// 身份证单独弹层录入：18 位号码直接摆在表单里容易被误触和误输，改成「录入/修改」入口。
const idCardSheetOpen = ref(false);
const idCardDraft = ref("");
const idCardError = ref("");

/** 已录入时只显示脱敏值，与服务端列表口径一致。 */
const idCardDisplay = computed(() => {
  const value = subjectDraft.idCard.trim();
  if (!value) return "未录入";
  if (value.length < 8) return value;
  return `${value.slice(0, 4)}**********${value.slice(-4)}`;
});

function openIdCardSheet(): void {
  if (operationLoading.value) return;
  idCardDraft.value = subjectDraft.idCard;
  idCardError.value = "";
  idCardSheetOpen.value = true;
}

function closeIdCardSheet(): void {
  idCardSheetOpen.value = false;
  idCardError.value = "";
}

function confirmIdCard(): void {
  const raw = idCardDraft.value.trim();
  if (!raw) {
    subjectDraft.idCard = "";
    closeIdCardSheet();
    return;
  }
  const normalized = normalizeIdCard(raw);
  if (!normalized) {
    idCardError.value = "请输入 18 位有效身份证号";
    return;
  }
  subjectDraft.idCard = normalized;
  closeIdCardSheet();
}
function onRelationChange(event: unknown) {
  if (operationLoading.value) return;
  const raw = (event as { detail?: { value?: string | number } }).detail?.value;
  const selected = SUBJECT_RELATION_OPTIONS[Number(raw ?? 0)];
  if (selected) relationType.value = selected.value;
}
const subjectSearchOptions = computed<AppSearchOption[]>(() => {
  const boundIds = new Set(items.value.map((item) => item.subject.subject_id));
  return subjectSearchResults.value
    .filter((item) => !boundIds.has(item.subject.subject_id))
    .map((item) => ({
      id: item.subject.subject_id,
      title: item.subject.display_name,
      description: item.subject.contacts.length
        ? item.subject.contacts.map((contact) => contact.display_value).join(" · ")
        : "未登记联系电话",
      meta: item.asset_labels.length
        ? item.asset_labels.join("；")
        : "当前小区已有主体",
    }));
});

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function resetValidation() {
  invalidField.value = null;
  validationMessage.value = "";
  operationError.value = "";
}

function closeOperation() {
  operationMode.value = null;
  activeBinding.value = null;
  subjectSearchResults.value = [];
  subjectSearchNextCursor.value = null;
  subjectSearchHasMore.value = false;
  subjectSearchQuery.value = "";
  subjectSearchSearched.value = false;
  subjectSearchSequence += 1;
  resetValidation();
}

function replaceSubjectDraft(next: SubjectDraft) {
  subjectDraft.subjectType = next.subjectType;
  subjectDraft.individualName = next.individualName;
  subjectDraft.organizationName = next.organizationName;
  subjectDraft.creditCode = next.creditCode;
  subjectDraft.idCard = next.idCard;
  subjectDraft.note = next.note;
  subjectDraft.contacts = next.contacts;
}

async function loadSubjects() {
  if (!props.roomId) return;
  status.value = "loading";
  listError.value = "";
  try {
    const data = await listRoomSubjects(props.roomId);
    items.value = data.items;
    status.value = data.items.length ? "ready" : "empty";
  } catch (error) {
    items.value = [];
    status.value =
      error instanceof ApiClientError && error.statusCode === 403
        ? "no-permission"
        : "error";
    listError.value = errorMessage(error, "主体关系加载失败，请稍后重试");
  }
}

function openCreate() {
  resetValidation();
  activeBinding.value = null;
  replaceSubjectDraft(createSubjectDraft());
  relationType.value = hasPrimaryOwner.value ? "co_owner" : "primary_owner";
  operationMode.value = "create";
}

function openBind() {
  resetValidation();
  activeBinding.value = null;
  existingSubjectDraft.subjectId = "";
  existingSubjectDraft.relationType = hasPrimaryOwner.value ? "contact" : "primary_owner";
  subjectSearchMode.value = "name";
  subjectSearchQuery.value = "";
  subjectSearchResults.value = [];
  subjectSearchNextCursor.value = null;
  subjectSearchHasMore.value = false;
  subjectSearchSearched.value = false;
  operationMode.value = "bind";
  void runSubjectSearch();
}

async function runSubjectSearch() {
  if (operationMode.value !== "bind") return;
  const input = buildSubjectSearchInput(
    subjectSearchMode.value,
    subjectSearchQuery.value,
  );
  if (!input.ok) {
    operationError.value = input.message;
    subjectSearchResults.value = [];
    subjectSearchNextCursor.value = null;
    subjectSearchHasMore.value = false;
    subjectSearchSearched.value = true;
    return;
  }
  const sequence = ++subjectSearchSequence;
  subjectSearchLoading.value = true;
  operationError.value = "";
  try {
    const data = await searchSubjects(input.value);
    if (sequence !== subjectSearchSequence) return;
    subjectSearchResults.value = data.items;
    subjectSearchNextCursor.value = data.next_cursor;
    subjectSearchHasMore.value = data.has_more;
    subjectSearchSearched.value = true;
    if (
      existingSubjectDraft.subjectId &&
      !data.items.some(
        (item) => item.subject.subject_id === existingSubjectDraft.subjectId,
      )
    ) {
      existingSubjectDraft.subjectId = "";
    }
  } catch (error) {
    if (sequence !== subjectSearchSequence) return;
    subjectSearchResults.value = [];
    subjectSearchNextCursor.value = null;
    subjectSearchHasMore.value = false;
    subjectSearchSearched.value = true;
    operationError.value = errorMessage(error, "主体搜索失败，请稍后重试");
  } finally {
    if (sequence === subjectSearchSequence) {
      subjectSearchLoading.value = false;
    }
  }
}

async function loadMoreSubjects() {
  if (!subjectSearchHasMore.value || !subjectSearchNextCursor.value) return;
  const input = buildSubjectSearchInput(subjectSearchMode.value, subjectSearchQuery.value);
  if (!input.ok) return;
  const sequence = subjectSearchSequence;
  subjectSearchLoadingMore.value = true;
  operationError.value = "";
  try {
    const data = await searchSubjects({
      ...input.value,
      cursor: subjectSearchNextCursor.value,
    });
    if (sequence !== subjectSearchSequence) return;
    const merged = [...subjectSearchResults.value, ...data.items].slice(0, 100);
    subjectSearchResults.value = merged;
    subjectSearchNextCursor.value = data.next_cursor;
    subjectSearchHasMore.value = data.has_more && merged.length < 100;
  } catch (error) {
    if (sequence === subjectSearchSequence) {
      operationError.value = errorMessage(error, "更多主体加载失败，请重试");
    }
  } finally {
    subjectSearchLoadingMore.value = false;
  }
}

function selectSubject(subjectId: string) {
  existingSubjectDraft.subjectId = subjectId;
  operationError.value = "";
}

async function openEdit(binding: RoomSubjectBindingData) {
  if (loadingBindingId.value || operationLoading.value) return;
  resetValidation();
  loadingBindingId.value = binding.binding_id;
  try {
    const subject = await getSubject(binding.subject.subject_id, true);
    activeBinding.value = { ...binding, subject };
    replaceSubjectDraft(createSubjectDraft(subject));
    operationMode.value = "edit";
  } catch (error) {
    operationError.value = errorMessage(error, "完整主体资料加载失败，请稍后重试");
  } finally {
    loadingBindingId.value = "";
  }
}

function openRole(binding: RoomSubjectBindingData) {
  resetValidation();
  activeBinding.value = binding;
  roleDraft.value = binding.relation_type;
  operationMode.value = "role";
}

function openUnbind(binding: RoomSubjectBindingData) {
  resetValidation();
  activeBinding.value = binding;
  unbindReason.value = "";
  operationMode.value = "unbind";
}

function addContact() {
  if (subjectDraft.contacts.length >= 10) return;
  subjectDraft.contacts.push({ value: "", label: "mobile" });
}

function removeContact(index: number) {
  subjectDraft.contacts.splice(index, 1);
}

function confirmAction(title: string, content: string): Promise<boolean> {
  return new Promise((resolve) => {
    uni.showModal({
      title,
      content,
      confirmText: "确认",
      cancelText: "取消",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
}

async function finishMutation(successMessage: string) {
  closeOperation();
  await loadSubjects();
  uni.showToast({ title: successMessage, icon: "success" });
}

async function submitCreate() {
  if (operationLoading.value) return;
  resetValidation();
  const result = validateSubjectDraft(subjectDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindRoomSubject(props.roomId, {
      subject: result.value,
      relation_type: relationType.value,
      source: "manual",
    });
    await finishMutation("主体已绑定");
  } catch (error) {
    operationError.value = errorMessage(error, "主体绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitExistingBinding() {
  if (operationLoading.value) return;
  resetValidation();
  const result = validateExistingSubjectBinding(existingSubjectDraft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await bindRoomSubject(props.roomId, result.value);
    await finishMutation("已有主体已绑定");
  } catch (error) {
    operationError.value = errorMessage(error, "已有主体绑定失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitSubjectEdit() {
  if (!activeBinding.value || operationLoading.value) return;
  resetValidation();
  const result = buildUpdateSubjectInput(subjectDraft, activeBinding.value.subject.version);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  operationLoading.value = true;
  try {
    await updateSubject(activeBinding.value.subject.subject_id, result.value);
    await finishMutation("主体资料已更新");
  } catch (error) {
    operationError.value = errorMessage(error, "主体资料保存失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitRole() {
  if (!activeBinding.value || operationLoading.value) return;
  resetValidation();
  if (roleDraft.value === activeBinding.value.relation_type) {
    operationError.value = "请选择不同的户号角色";
    return;
  }
  if (roleDraft.value === "primary_owner") {
    const confirmed = await confirmAction(
      "确认设为主业主",
      "若当前户号已有主业主，系统会在同一事务中将原主业主转为共同业主。",
    );
    if (!confirmed) return;
  }
  operationLoading.value = true;
  try {
    await updateRoomSubjectBinding(
      props.roomId,
      activeBinding.value.binding_id,
      { version: activeBinding.value.version, relation_type: roleDraft.value },
    );
    await finishMutation("户号角色已更新");
  } catch (error) {
    operationError.value = errorMessage(error, "户号角色更新失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

async function submitUnbind() {
  if (!activeBinding.value || operationLoading.value) return;
  resetValidation();
  const result = validateUnbindReason(unbindReason.value);
  if (!result.ok) {
    invalidField.value = "reason";
    validationMessage.value = result.message;
    return;
  }
  const confirmed = await confirmAction(
    "确认解除关系",
    `将解除${activeBinding.value.subject.display_name}与当前户号的有效关系，历史记录仍会保留。`,
  );
  if (!confirmed) return;
  operationLoading.value = true;
  try {
    await unbindRoomSubject(props.roomId, activeBinding.value.binding_id, {
      version: activeBinding.value.version,
      reason: result.value,
    });
    await finishMutation("主体关系已解除");
  } catch (error) {
    operationError.value = errorMessage(error, "主体关系解除失败，请稍后重试");
  } finally {
    operationLoading.value = false;
  }
}

watch(
  () => props.roomId,
  () => {
    closeOperation();
    void loadSubjects();
  },
  { immediate: true },
);

watch([subjectSearchQuery, subjectSearchMode], () => {
  if (operationMode.value !== "bind") return;
  if (subjectSearchTimer) clearTimeout(subjectSearchTimer);
  subjectSearchTimer = setTimeout(() => {
    void runSubjectSearch();
  }, 350);
});

onBeforeUnmount(() => {
  if (subjectSearchTimer) clearTimeout(subjectSearchTimer);
});
</script>

<template>
  <section class="subjects-section" aria-labelledby="room-subjects-title">
    <view class="subjects-section__heading">
      <view class="subjects-section__heading-copy">
        <text id="room-subjects-title" class="subjects-section__title">户号主体</text>
        <text v-if="status === 'ready' && items.length" class="subjects-section__count">
          {{ items.length }} 个关系
        </text>
      </view>
      <view v-if="editable" class="subjects-section__heading-actions">
        <text
          class="subjects-section__pill"
          role="button"
          :aria-disabled="operationLoading"
          data-testid="create-subject"
          @click="openCreate"
        >
          {{ status === "empty" || !items.length ? "新建主体" : "+ 添加" }}
        </text>
        <text
          v-if="status === 'ready' && items.length"
          class="subjects-section__ghost-link"
          role="button"
          data-testid="bind-existing-subject"
          @click="openBind"
        >绑定已有 ›</text>
      </view>
    </view>

    <view :id="`room-subjects-content-${roomId}`" class="subjects-section__content">
    <AppNotice
      v-if="!editable"
      tone="info"
      title="主体关系只读"
      description="当前户号状态不允许修改，但仍可查看已有脱敏关系。"
    />

    <AppNotice
      v-if="operationError && !operationMode"
      tone="error"
      title="操作未完成"
      :description="operationError"
    />

    <AppStatePanel
      v-if="status === 'loading'"
      kind="loading"
      title="正在加载户号主体"
      description="正在获取最新有效关系和脱敏联系电话。"
    />
    <AppStatePanel
      v-else-if="status === 'empty'"
      kind="empty"
      compact
      icon-name="users"
      title="尚未登记主体"
      action-label="绑定已有主体"
      action-test-id="bind-existing-subject"
      @action="openBind"
    />
    <AppStatePanel
      v-else-if="status === 'no-permission'"
      kind="no-permission"
      title="无权查看户号主体"
      :description="listError"
    />
    <AppStatePanel
      v-else-if="status === 'error'"
      kind="error"
      title="户号主体加载失败"
      :description="listError"
      action-label="重新加载"
      @action="loadSubjects"
    />

    <view v-else class="subjects-list" role="list">
      <view
        v-for="binding in items"
        :key="binding.binding_id"
        class="subject-row"
        :class="{ 'subject-row--clickable': editable }"
        role="listitem"
        :data-testid="`subject-row-${binding.subject.subject_id}`"
        @click="editable && openEdit(binding)"
      >
        <view class="subject-row__main">
          <view class="subject-row__identity">
            <text class="subject-row__name">{{ binding.subject.display_name }}</text>
            <text class="subject-row__type">
              {{ subjectTypeLabel(binding.subject.subject_type) }}
            </text>
            <text
              class="subject-row__role"
              :class="{ 'subject-row__role--primary': binding.relation_type === 'primary_owner' }"
            >
              {{ subjectRelationLabel(binding.relation_type) }}
            </text>
          </view>
          <text class="subject-row__phones">
            {{
              binding.subject.contacts.length
                ? binding.subject.contacts.map((contact) => contact.display_value).join(' · ')
                : '未登记联系电话'
            }}
          </text>
          <text
            v-if="binding.subject.display_credit_code"
            class="subject-row__credit-code"
          >
            信用代码 {{ binding.subject.display_credit_code }}
          </text>
          <text
            v-if="binding.subject.display_id_card"
            class="subject-row__credit-code"
            data-testid="subject-id-card-masked"
          >
            身份证 {{ binding.subject.display_id_card }}
          </text>
          <text class="subject-row__meta">
            联系电话默认脱敏，完整资料仅在显式操作中显示
          </text>
        </view>
        <view v-if="editable" class="subject-row__actions">
          <AppButton
            variant="ghost"
            :block="false"
            :loading="loadingBindingId === binding.binding_id"
            :disabled="Boolean(loadingBindingId) || operationLoading"
            :data-testid="`edit-subject-${binding.subject.subject_id}`"
            @click.stop="openEdit(binding)"
          >
            完整资料
          </AppButton>
          <AppButton
            variant="ghost"
            :block="false"
            :disabled="Boolean(loadingBindingId) || operationLoading"
            :data-testid="`role-subject-${binding.subject.subject_id}`"
            @click.stop="openRole(binding)"
          >
            调整角色
          </AppButton>
          <AppButton
            variant="danger"
            :block="false"
            :disabled="Boolean(loadingBindingId) || operationLoading"
            :data-testid="`unbind-subject-${binding.subject.subject_id}`"
            @click.stop="openUnbind(binding)"
          >
            解除
          </AppButton>
        </view>
        <text
          v-if="!editable"
          class="subject-row__arrow"
          aria-hidden="true"
        >›</text>
      </view>
    </view>

    <view v-if="operationMode" class="operation-panel">
      <view class="operation-panel__heading">
        <view>
          <text class="operation-panel__title">{{ operationTitle }}</text>
          <text v-if="activeBinding" class="operation-panel__subject">
            {{ activeBinding.subject.display_name }} ·
            {{ subjectRelationLabel(activeBinding.relation_type) }}
          </text>
        </view>
        <AppButton
          variant="ghost"
          :block="false"
          :disabled="operationLoading"
          @click="closeOperation"
        >
          取消
        </AppButton>
      </view>

      <template v-if="operationMode === 'create' || operationMode === 'edit'">
        <AppNotice
          v-if="operationMode === 'edit'"
          tone="warning"
          title="正在处理敏感资料"
          description="完整号码和备注只在本次显式编辑中显示，请勿截图或转发。"
        />
        <view v-if="operationMode === 'create'" class="subject-type-control">
          <text class="subject-type-control__label">主体类型</text>
          <view class="subject-type-control__options" role="group" aria-label="主体类型">
            <view
              class="subject-type-control__pick"
              :class="{ 'subject-type-control__pick--on': subjectDraft.subjectType === 'individual' }"
              role="button"
              data-testid="subject-type-individual"
              @click="subjectDraft.subjectType = 'individual'"
            >自然人</view>
            <view
              class="subject-type-control__pick"
              :class="{ 'subject-type-control__pick--on': subjectDraft.subjectType === 'organization' }"
              role="button"
              data-testid="subject-type-organization"
              @click="subjectDraft.subjectType = 'organization'"
            >企业主体</view>
          </view>
          <text class="operation-panel__help">
            企业主体用于经营者、承租企业和产权单位，不会自动成为业主。
          </text>
        </view>
        <AppFormField
          v-if="subjectDraft.subjectType === 'individual'"
          v-model="subjectDraft.individualName"
          label="姓名"
          placeholder="请输入姓名"
          :maxlength="80"
          :disabled="operationLoading"
          :error="subjectFieldError('individualName')"
          data-testid="subject-name-field"
        />
        <!-- 身份证：个人主体专用，加密存储，列表只显示脱敏值；录入走独立弹层 -->
        <view
          v-if="subjectDraft.subjectType === 'individual'"
          class="id-card-block"
          data-testid="subject-id-card-block"
        >
          <text class="id-card-block__label">身份证号（选填）</text>
          <view class="id-card-block__row">
            <text
              class="id-card-block__value"
              :class="{ 'id-card-block__value--empty': !subjectDraft.idCard.trim() }"
              data-testid="subject-id-card-value"
            >{{ idCardDisplay }}</text>
            <text
              class="id-card-block__action"
              role="button"
              :aria-label="subjectDraft.idCard.trim() ? '修改身份证号' : '录入身份证号'"
              data-testid="subject-id-card-entry"
              @click="openIdCardSheet"
            >{{ subjectDraft.idCard.trim() ? "修改" : "录入" }}</text>
          </view>
          <text v-if="subjectFieldError('idCard')" class="id-card-block__error">
            {{ subjectFieldError("idCard") }}
          </text>
        </view>
        <template v-else>
          <AppFormField
            v-model="subjectDraft.organizationName"
            label="企业名称"
            placeholder="请输入营业执照上的完整名称"
            :maxlength="160"
            :disabled="operationLoading"
            :error="subjectFieldError('organizationName')"
            data-testid="subject-organization-name-field"
          />
          <AppFormField
            v-model="subjectDraft.creditCode"
            label="统一社会信用代码"
            placeholder="18 位代码，仅用于受保护精确匹配"
            :maxlength="24"
            :disabled="operationLoading"
            :error="subjectFieldError('creditCode')"
            data-testid="subject-credit-code-field"
          />
        </template>
        <view class="contact-list">
          <view
            v-for="(contact, index) in subjectDraft.contacts"
            :key="index"
            class="contact-row"
          >
            <AppFormField
              v-model="contact.value"
              :label="index === 0 ? '主电话' : `联系电话 ${index + 1}`"
              placeholder="手机号或带国家码电话"
              :disabled="operationLoading"
              :error="index === 0 ? subjectFieldError('contacts') : ''"
              :data-testid="`subject-phone-field-${index}`"
            />
            <AppSelectField
              v-model="contact.label"
              label="电话类型"
              :options="SUBJECT_CONTACT_LABEL_OPTIONS"
              :disabled="operationLoading"
            />
            <text
              class="contact-link contact-link--danger"
              role="button"
              :aria-disabled="operationLoading"
              @click="removeContact(index)"
            >删除电话</text>
          </view>
          <text
            v-if="subjectDraft.contacts.length < 10"
            class="contact-link"
            role="button"
            :aria-disabled="operationLoading"
            @click="addContact"
          >＋ 增加电话</text>
          <text v-if="!subjectDraft.contacts.length" class="operation-panel__help">
            可暂不登记电话；增加后的第一项将作为主电话。
          </text>
        </view>
        <picker
          v-if="operationMode === 'create'"
          mode="selector"
          :range="SUBJECT_RELATION_OPTIONS.map((option) => option.label)"
          :value="SUBJECT_RELATION_OPTIONS.findIndex((option) => option.value === relationType)"
          :disabled="operationLoading"
          @change="onRelationChange"
        >
          <view class="relation-row" role="button">
            <text class="relation-row__label">关系类型</text>
            <view class="relation-row__value">
              <text>{{ subjectRelationLabel(relationType) }}</text>
              <text class="relation-row__caret" aria-hidden="true">▾</text>
            </view>
          </view>
        </picker>
        <AppFormField
          v-model="subjectDraft.note"
          label="内部备注"
          placeholder="选填，仅有写权限的成员可查看"
          :maxlength="500"
          :disabled="operationLoading"
          :error="subjectFieldError('note')"
          data-testid="subject-note-field"
        />
      </template>

      <template v-else-if="operationMode === 'bind'">
        <AppSelectField
          v-model="subjectSearchMode"
          label="搜索方式"
          :options="SUBJECT_SEARCH_MODE_OPTIONS"
          :disabled="operationLoading"
        />
        <AppSearchSelect
          v-model:query="subjectSearchQuery"
          label="搜索当前小区主体"
          :placeholder="
            subjectSearchMode === 'phone'
              ? '输入完整手机号'
              : subjectSearchMode === 'credit_code'
                ? '输入完整统一社会信用代码'
                : '输入姓名或企业名称，可留空查看已有主体'
          "
          :help="
            subjectSearchMode === 'phone'
              ? '完整手机号只用于服务端 HMAC 精确匹配，不会返回或记录明文。'
              : subjectSearchMode === 'credit_code'
                ? '信用代码只用于服务端 HMAC 精确匹配，结果仍保持脱敏。'
                : '结果只展示主体类型、脱敏联系方式和已有资产。'
          "
          :results="subjectSearchOptions"
          :selected-id="existingSubjectDraft.subjectId"
          :loading="subjectSearchLoading"
          :disabled="operationLoading"
          :searched="subjectSearchSearched"
          data-testid="existing-subject-search"
          @search="runSubjectSearch"
          @select="selectSubject"
        />
        <AppButton
          v-if="subjectSearchHasMore"
          variant="secondary"
          :loading="subjectSearchLoadingMore"
          :disabled="operationLoading"
          @click="loadMoreSubjects"
        >加载更多主体</AppButton>
        <AppNotice
          v-if="existingSubjectDraft.subjectId"
          tone="success"
          title="已选择主体"
          description="提交后会把该主体绑定到当前户号，不会创建重复主数据。"
        />
        <AppSelectField
          v-model="existingSubjectDraft.relationType"
          label="户号角色"
          :options="SUBJECT_RELATION_OPTIONS"
          :disabled="operationLoading"
        />
      </template>

      <template v-else-if="operationMode === 'role'">
        <AppSelectField
          v-model="roleDraft"
          label="新的户号角色"
          :options="SUBJECT_RELATION_OPTIONS"
          :disabled="operationLoading"
        />
        <AppNotice
          v-if="roleDraft === 'primary_owner'"
          tone="warning"
          title="主业主将原子替换"
          description="若已有主业主，提交后原主业主会自动转为共同业主并保留历史。"
        />
      </template>

      <template v-else-if="operationMode === 'unbind'">
        <AppNotice
          tone="warning"
          title="解除后不删除历史"
          description="该关系会变为停用状态，并记录结束时间和解除原因。"
        />
        <AppFormField
          v-model="unbindReason"
          label="解除原因"
          placeholder="至少填写 2 个字符"
          :maxlength="500"
          :disabled="operationLoading"
          :error="invalidField === 'reason' ? validationMessage : ''"
          data-testid="unbind-reason-field"
        />
      </template>

      <AppNotice
        v-if="operationError"
        tone="error"
        title="操作未完成"
        :description="operationError"
      />

      <AppButton
        :variant="operationMode === 'unbind' ? 'danger' : 'primary'"
        :loading="operationLoading"
        :disabled="operationLoading"
        data-testid="submit-subjects-operation"
        @click="
          operationMode === 'create'
            ? submitCreate()
            : operationMode === 'bind'
              ? submitExistingBinding()
              : operationMode === 'edit'
                ? submitSubjectEdit()
                : operationMode === 'role'
                  ? submitRole()
                  : submitUnbind()
        "
      >
        {{
          operationLoading
            ? '正在提交…'
            : operationMode === 'create'
              ? '创建并绑定'
              : operationMode === 'bind'
                ? '绑定已有主体'
                : operationMode === 'edit'
                  ? '保存完整资料'
                  : operationMode === 'role'
                    ? '保存户号角色'
                    : '确认解除关系'
        }}
      </AppButton>
    </view>
    </view>
  </section>

  <!-- 身份证录入弹层：号码不在主表单里常驻，避免误触和误输 -->
  <view
    v-if="idCardSheetOpen"
    class="id-card-sheet"
    role="dialog"
    aria-modal="true"
    aria-label="录入身份证号"
    data-testid="subject-id-card-sheet"
  >
    <view class="id-card-sheet__backdrop" @click="closeIdCardSheet" />
    <view class="id-card-sheet__panel">
      <view class="id-card-sheet__header">
        <text class="id-card-sheet__title">录入身份证号</text>
        <text
          class="id-card-sheet__close"
          role="button"
          aria-label="关闭身份证录入"
          @click="closeIdCardSheet"
        >×</text>
      </view>
      <view class="id-card-sheet__body">
        <AppFormField
          v-model="idCardDraft"
          test-id="subject-id-card-input"
          label="身份证号"
          placeholder="18 位身份证号，加密保存"
          :maxlength="18"
          :disabled="operationLoading"
        />
        <text class="id-card-sheet__hint">
          按 GB 11643 校验位校验；保存后列表只显示脱敏值，明文仅在有写权限的成员显式查看时返回。
        </text>
        <text v-if="idCardError" class="id-card-sheet__error" data-testid="subject-id-card-error">
          {{ idCardError }}
        </text>
      </view>
      <view class="id-card-sheet__footer">
        <AppButton variant="secondary" :block="false" @click="closeIdCardSheet">取消</AppButton>
        <AppButton
          :block="false"
          :disabled="operationLoading"
          data-testid="subject-id-card-confirm"
          @click="confirmIdCard"
        >确定</AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

/* 身份证入口：行内展示脱敏值 + 录入/修改动作 */
.id-card-block {
  display: flex;
  padding: 20rpx 0;
  flex-direction: column;
  gap: 10rpx;
}

.id-card-block__label {
  color: $color-text-secondary;
  font-size: $font-caption;
}

.id-card-block__row {
  display: flex;
  min-height: 88rpx;
  padding: 0 20rpx;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  background: $color-surface-muted;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card-v2;
}

.id-card-block__value {
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.id-card-block__value--empty {
  color: $color-text-faint;
  font-weight: 500;
}

/* 命中区 88rpx */
.id-card-block__action {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  margin-right: -12rpx;
  align-items: center;
  justify-content: center;
  color: $color-primary;
  font-size: $font-caption;
  font-weight: 700;
}

.id-card-block__error {
  color: $color-danger;
  font-size: $font-caption;
}

/* 身份证录入弹层 */
.id-card-sheet {
  position: fixed;
  z-index: 1000;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.id-card-sheet__backdrop {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: rgba(20, 33, 61, 0.36);
}

.id-card-sheet__panel {
  position: relative;
  z-index: 1;
  display: flex;
  width: 100%;
  max-height: 78vh;
  flex: 0 0 auto;
  flex-direction: column;
  overflow: hidden;
  background: $color-surface;
  border-radius: 32rpx 32rpx 0 0;
  box-shadow: 0 -16rpx 64rpx rgba(20, 33, 61, 0.2);
}

.id-card-sheet__header {
  display: flex;
  padding: 28rpx $spacing-2 20rpx;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  border-bottom: 2rpx solid $color-border-subtle;
}

.id-card-sheet__title {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 800;
}

.id-card-sheet__close {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  margin: -20rpx -20rpx -20rpx 0;
  align-items: center;
  justify-content: center;
  color: $color-text-muted;
  font-size: 44rpx;
  line-height: 1;
}

.id-card-sheet__body {
  min-height: 0;
  flex: 1 1 auto;
  overflow-y: auto;
  padding: $spacing-2;
}

.id-card-sheet__hint {
  display: block;
  margin-top: $spacing-1;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 1.6;
}

.id-card-sheet__error {
  display: block;
  margin-top: $spacing-1;
  color: $color-danger;
  font-size: $font-caption;
}

.id-card-sheet__footer {
  display: flex;
  padding: 20rpx $spacing-2 calc(24rpx + constant(safe-area-inset-bottom));
  padding: 20rpx $spacing-2 calc(24rpx + env(safe-area-inset-bottom));
  gap: $spacing-1;
  border-top: 2rpx solid $color-border-subtle;
}

.subjects-section {
  display: flex;
  margin-top: $spacing-5;
  padding: 6rpx 24rpx 20rpx;
  flex-direction: column;
  gap: $spacing-2;
  background: #fff;
  border: 1rpx solid #f0ddd3;
  border-radius: 24rpx;
}

.subjects-section__heading,
.operation-panel__heading,
.subject-row__identity,
.subject-row__actions,
.subjects-section__heading-actions {
  display: flex;
  align-items: center;
}

.subjects-section__heading,
.operation-panel__heading {
  justify-content: space-between;
  gap: $spacing-2;
}

.subjects-section__heading > view:first-child,
.operation-panel__heading > view:first-child,
.subject-row__main {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.subjects-section__heading > view:first-child,
.operation-panel__heading > view:first-child {
  gap: $spacing-half;
}

.subjects-section__heading-copy {
  display: flex;
  flex-direction: column;
  gap: $spacing-half;
}

.subjects-section__title,
.operation-panel__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 48rpx;
}

.subjects-section__count {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.subjects-section__ghost-link {
  display: inline-flex;
  align-items: center;
  color: #c2410c;
  font-size: 23rpx;
  font-weight: 800;
  line-height: 56rpx;
  white-space: nowrap;
}

.subjects-section__pill {
  display: inline-flex;
  height: 56rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  color: #c2410c;
  font-size: 23rpx;
  font-weight: 800;
  background: #fff1e6;
  border: 1rpx solid #f5c9a8;
  border-radius: $radius-pill;
  white-space: nowrap;
}

.subjects-section__summary,
.operation-panel__subject,
.operation-panel__help,
.subject-row__meta {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 36rpx;
}

.subjects-section__content {
  display: flex;
  flex-direction: column;
  gap: $spacing-2;
}

.subjects-section__heading-actions,
.subject-row__actions {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: $spacing-1;
}

.subjects-section__heading-actions :deep(.app-button),
.subject-row__actions :deep(.app-button),
.operation-panel__heading :deep(.app-button) {
  min-height: $touch-min;
  padding: $spacing-half $spacing-1-5;
  font-size: $font-small;
}

.subjects-list {
  border-top: 2rpx solid #f5e7de;
}

.subject-row {
  display: flex;
  padding: $spacing-2 0;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
  border-bottom: 2rpx solid #f5e7de;
}

.subject-row--clickable:active {
  background: #fffaf7;
}

.subject-row__arrow {
  flex: 0 0 auto;
  padding-top: 14rpx;
  color: #c8b3a8;
  font-size: 28rpx;
  line-height: 1;
}

.subject-row__main {
  flex: 1;
  gap: $spacing-half;
}

.subject-row__identity {
  flex-wrap: wrap;
  gap: $spacing-1;
}

.subject-row__name {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
}

.subject-row__role {
  padding: 4rpx $spacing-1;
  color: $color-info;
  font-size: $font-caption;
  font-weight: 650;
  line-height: 32rpx;
  background: $color-info-soft;
  border-radius: $radius-sm;
}

.subject-row__type {
  padding: 4rpx $spacing-1;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 650;
  line-height: 32rpx;
  background: $color-tag-neutral;
  border-radius: $radius-sm;
}

.subject-row__role--primary {
  color: $color-primary-text;
  background: $color-primary-soft;
}

.subject-row__phones,
.subject-row__credit-code {
  color: $color-text-primary;
  font-size: $font-small;
  line-height: 38rpx;
}

.subject-row__credit-code {
  overflow-wrap: anywhere;
  color: $color-text-secondary;
}

.subject-row__meta {
  overflow-wrap: anywhere;
}

.subject-row__actions {
  flex: 0 0 auto;
  max-width: 340rpx;
}

.operation-panel {
  display: flex;
  margin-top: $spacing-1;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
  border-bottom: 2rpx solid $color-border;
}

.subject-type-control,
.contact-list,
.contact-row {
  display: flex;
  flex-direction: column;
  gap: $spacing-1-5;
}

.subject-type-control__label {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 650;
}

.subject-type-control__options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16rpx;
}

.subject-type-control__pick {
  height: 76rpx;
  color: $color-text-secondary;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 72rpx;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.subject-type-control__pick--on {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-color: $color-primary;
}

.contact-link {
  display: inline-block;
  color: #c2410c;
  font-size: 25rpx;
  font-weight: 800;
  line-height: 44rpx;
  white-space: nowrap;
}

.contact-link--danger {
  color: #c9363d;
}

.relation-row {
  display: flex;
  min-height: 88rpx;
  padding: 0 24rpx;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  background: #fcfaf8;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.relation-row__label {
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 700;
}

.relation-row__value {
  display: flex;
  align-items: center;
  gap: 12rpx;
  color: $color-text-secondary;
  font-size: 25rpx;
}

.relation-row__caret {
  color: $color-text-muted;
  font-size: 24rpx;
}

.contact-row {
  display: grid;
  padding-bottom: $spacing-2;
  grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr) auto;
  align-items: end;
  border-bottom: 2rpx solid $color-border;
}

@media (max-width: 520px) {
  .subjects-section__heading,
  .operation-panel__heading,
  .subject-row {
    align-items: stretch;
    flex-direction: column;
  }

  .subjects-section__heading-actions,
  .subject-row__actions {
    width: 100%;
    justify-content: flex-start;
  }

  .subject-row__actions {
    max-width: none;
  }

  .contact-row {
    grid-template-columns: 1fr;
    align-items: stretch;
  }
}
</style>
