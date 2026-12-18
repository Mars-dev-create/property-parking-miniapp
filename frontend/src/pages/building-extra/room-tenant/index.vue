<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppFormField from "@/components/base/AppFormField.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import {
  buildUpdateSubjectInput,
  createSubjectDraft,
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
} from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const activeBinding = ref<RoomSubjectBindingData | null>(null);
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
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
    errorMessage.value = "缺少户号编号，无法加载租户信息";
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
    const tenantBinding = subjects.items.find(
      (item) => item.status === "active" && item.relation_type === "tenant",
    );
    if (tenantBinding) {
      const full = await getSubject(tenantBinding.subject.subject_id, true);
      activeBinding.value = { ...tenantBinding, subject: full };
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
  if (!room.value || submitting.value) return;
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
        relation_type: "tenant",
        source: "manual",
      });
    }
    uni.showToast({ title: "租户信息已保存", icon: "success" });
    uni.navigateBack();
  } catch (error) {
    errorMessage.value = errorText(error, "租户信息保存失败，请稍后重试");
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
    :title="activeBinding ? '修改租户信息' : '添加租户信息'"
    :identity="identity"
    :page-state="pageState"
    state-title="正在准备租户信息"
    :state-description="errorMessage || '当前账号无权添加租户。'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :submitting="submitting"
    @back="goBack"
    @save="submit"
    @state-action="load"
  >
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
      test-id="tenant-name"
      label="姓名"
      placeholder="请输入租户姓名"
      :maxlength="80"
      :disabled="submitting"
      :error="fieldError('individualName')"
    />
    <template v-else>
      <AppFormField
        v-model="draft.organizationName"
        test-id="tenant-org-name"
        label="企业名称"
        :maxlength="160"
        :disabled="submitting"
        :error="fieldError('organizationName')"
      />
      <AppFormField
        v-model="draft.creditCode"
        test-id="tenant-credit-code"
        label="统一社会信用代码"
        :maxlength="24"
        :disabled="submitting"
        :error="fieldError('creditCode')"
      />
    </template>
    <AppFormField
      v-if="draft.subjectType === 'individual'"
      :model-value="primaryPhone"
      test-id="tenant-phone"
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
