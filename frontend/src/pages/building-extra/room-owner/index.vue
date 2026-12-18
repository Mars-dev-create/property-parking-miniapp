<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppFormField from "@/components/base/AppFormField.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import {
  createSubjectDraft,
  buildUpdateSubjectInput,
  roomSheetIdentity,
  validateSubjectDraft,
  type SubjectDraft,
  type SubjectDraftField,
} from "@/pages/building/model";
import {
  bindRoomSubject,
  getRoom,
  getSubject,
  listRoomSubjects,
  updateSubject,
  type RoomDetailData,
  type RoomSubjectBindingData,
  type RoomSubjectRelationType,
} from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
const hasPrimaryOwner = ref(false);
const activeBinding = ref<RoomSubjectBindingData | null>(null);
const relationType = ref<RoomSubjectRelationType>("primary_owner");
const draft = reactive<SubjectDraft>(createSubjectDraft());
const invalidField = ref<SubjectDraftField | null>(null);
const validationMessage = ref("");

const identity = computed(() => {
  const next = roomSheetIdentity(room.value);
  return next.roomNo ? `${next.buildingName} · ${next.roomNo}` : next.buildingName;
});
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !room.value) return "error" as const;
  if (!scopeStore.hasPermission("building.write")) return "no-permission" as const;
  return null;
});
const primaryPhone = computed(() => draft.contacts[0]?.value ?? "");
const extraContactCount = computed(() => Math.max(draft.contacts.length - 1, 0));
function fieldError(field: SubjectDraftField): string {
  return invalidField.value === field ? validationMessage.value : "";
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function resetForm() {
  if (submitting.value) return;
  Object.assign(draft, createSubjectDraft());
  invalidField.value = null;
  validationMessage.value = "";
  errorMessage.value = "";
}

function setPrimaryPhone(value: string): void {
  const contact = draft.contacts[0];
  if (!contact) {
    draft.contacts.push({ value: value.replace(/\D/g, "").slice(0, 11), label: "mobile" });
    return;
  }
  contact.value = value.replace(/\D/g, "").slice(0, 11);
}

async function load() {
  if (!roomId.value) {
    loading.value = false;
    errorMessage.value = "缺少户号编号，无法加载业主信息";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    const [nextRoom, subjects] = await Promise.all([
      getRoom(roomId.value),
      listRoomSubjects(roomId.value),
    ]);
    room.value = nextRoom;
    hasPrimaryOwner.value = subjects.items.some(
      (item) => item.status === "active" && item.relation_type === "primary_owner",
    );
    relationType.value = hasPrimaryOwner.value ? "co_owner" : "primary_owner";
    const ownerBinding = subjects.items.find(
      (item) =>
        item.status === "active" &&
        (item.relation_type === "primary_owner" || item.relation_type === "co_owner"),
    );
    if (ownerBinding) {
      const full = await getSubject(ownerBinding.subject.subject_id, true);
      activeBinding.value = { ...ownerBinding, subject: full };
      Object.assign(draft, createSubjectDraft(full));
    } else {
      activeBinding.value = null;
      Object.assign(draft, createSubjectDraft());
    }
  } catch (error) {
    room.value = null;
    errorMessage.value = errorText(error, "户号信息加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function goBack() {
  uni.navigateBack();
}

async function submit() {
  if (submitting.value) return;
  uni.hideKeyboard();
  if (!scopeStore.hasPermission("building.write")) {
    errorMessage.value = "当前账号无权修改业主信息";
    return;
  }
  if (!room.value) {
    errorMessage.value = "户号信息尚未加载完成，请稍后重试";
    return;
  }
  invalidField.value = null;
  validationMessage.value = "";
  errorMessage.value = "";
  const result = validateSubjectDraft(draft);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    return;
  }
  submitting.value = true;
  try {
    if (activeBinding.value) {
      const update = buildUpdateSubjectInput(draft, activeBinding.value.subject.version);
      if (!update.ok) {
        invalidField.value = update.field;
        validationMessage.value = update.message;
        return;
      }
      await updateSubject(activeBinding.value.subject.subject_id, update.value);
    } else {
      await bindRoomSubject(room.value.room_id, {
        subject: result.value,
        relation_type: relationType.value,
        source: "manual",
      });
    }
    uni.showToast({ title: "业主信息已保存", icon: "success" });
    uni.navigateBack();
  } catch (error) {
    errorMessage.value = errorText(error, "业主信息保存失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  void load();
});
</script>

<template>
  <RoomRegisterPageShell
    :title="activeBinding ? '修改业主信息' : '添加业主信息'"
    :identity="identity"
    :page-state="pageState"
    state-title="正在准备业主信息"
    :state-description="errorMessage || '当前账号无权添加业主。'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :submitting="submitting"
    :header-action-label="activeBinding ? '重新填写' : '新增'"
    @back="goBack"
    @save="submit"
    @header-action="resetForm"
    @state-action="load"
  >
    <view v-if="activeBinding" class="relation-row">
      <text class="relation-row__label">关系</text>
      <text class="relation-row__value">
        {{ activeBinding.relation_type === "primary_owner" ? "主业主" : "共同业主" }}
      </text>
    </view>
    <view v-else class="relation-row">
      <text class="relation-row__label">关系</text>
      <text class="relation-row__value">{{ relationType === "primary_owner" ? "主业主" : "共同业主" }}</text>
    </view>
    <view class="subject-type-control">
      <button
        class="pill-action subject-type-pill"
        :class="{ 'subject-type-pill--active': draft.subjectType === 'individual' }"
        :disabled="submitting"
        @click="draft.subjectType = 'individual'"
      >自然人</button>
      <button
        class="pill-action subject-type-pill"
        :class="{ 'subject-type-pill--active': draft.subjectType === 'organization' }"
        :disabled="submitting"
        @click="draft.subjectType = 'organization'"
      >企业主体</button>
    </view>
    <AppFormField
      v-if="draft.subjectType === 'individual'"
      v-model="draft.individualName"
      test-id="owner-name"
      label="姓名"
      placeholder="请输入姓名"
      :maxlength="80"
      :disabled="submitting"
      :error="fieldError('individualName')"
    />
    <template v-else>
      <AppFormField
        v-model="draft.organizationName"
        test-id="owner-org-name"
        label="企业名称"
        :maxlength="160"
        :disabled="submitting"
        :error="fieldError('organizationName')"
      />
      <AppFormField
        v-model="draft.creditCode"
        test-id="owner-credit-code"
        label="统一社会信用代码"
        :maxlength="24"
        :disabled="submitting"
        :error="fieldError('creditCode')"
      />
    </template>
    <AppFormField
      v-if="draft.subjectType === 'individual'"
      :model-value="primaryPhone"
      test-id="owner-phone"
      label="手机"
      placeholder="11 位手机号"
      input-type="number"
      :maxlength="11"
      :disabled="submitting"
      :error="fieldError('contacts')"
      @update:model-value="setPrimaryPhone"
    />
    <text v-if="extraContactCount" class="kept-contacts">
      另有 {{ extraContactCount }} 个联系电话会随本次保存保留，此页不能增删。
    </text>
  </RoomRegisterPageShell>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.relation-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1-5;
}

.relation-row__label {
  color: $color-text-secondary;
  font-size: $font-small;
}

.relation-row__value {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
}

.subject-type-control {
  display: flex;
  gap: $spacing-1;
}

.subject-type-pill {
  flex: 1;
  margin: 0;
}

.subject-type-pill::after {
  border: 0;
}

.subject-type-pill--active {
  color: $color-text-inverse;
  background: $color-primary;
  border-color: $color-primary;
}

.kept-contacts {
  color: $color-text-muted;
  font-size: $font-small;
  line-height: 1.45;
}
</style>
