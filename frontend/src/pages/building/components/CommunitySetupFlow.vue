<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { storeToRefs } from "pinia";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import { validateBuildingDraft } from "@/pages/building/model";
import { bootstrapWorkspace } from "@/services/workspaces";
import { useBuildingGenerationStore } from "@/stores/building-generation";
import { useScopeStore } from "@/stores/scope";

const emit = defineEmits<{
  completed: [buildingId: string];
}>();

const scopeStore = useScopeStore();
const generationStore = useBuildingGenerationStore();
const { draft } = storeToRefs(generationStore);

const tenantName = ref("");
const communityName = ref("");
const submitting = ref(false);
const errorMessage = ref("");
const refugeFloorsModel = computed({
  get: () => draft.value.refugeFloors ?? "",
  set: (value: string) => {
    draft.value.refugeFloors = value;
  },
});
const excludedRoomsModel = computed({
  get: () => draft.value.excludedRoomNumbers ?? "",
  set: (value: string) => {
    draft.value.excludedRoomNumbers = value;
  },
});

onMounted(() => {
  generationStore.initializeNew();
});

function apiError(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

function fieldError(field: string): string {
  if (!errorMessage.value.startsWith(`${field}:`)) return "";
  return errorMessage.value.slice(field.length + 1);
}

function cancel() {
  if (submitting.value) return;
  errorMessage.value = "";
  tenantName.value = "";
  communityName.value = "";
  generationStore.initializeNew();
}

async function save() {
  if (submitting.value) return;
  const normalizedTenantName = tenantName.value.trim().replace(/\s+/g, " ");
  const normalizedCommunityName = communityName.value.trim().replace(/\s+/g, " ");
  if (normalizedTenantName.length < 2) {
    errorMessage.value = "tenantName:物业组织名称至少需要 2 个字符";
    return;
  }
  if (normalizedCommunityName.length < 2) {
    errorMessage.value = "communityName:小区名称至少需要 2 个字符";
    return;
  }

  const result = validateBuildingDraft(draft.value);
  if (!result.ok) {
    errorMessage.value = `${result.field}:${result.message}`;
    return;
  }

  submitting.value = true;
  errorMessage.value = "";
  try {
    const created = await bootstrapWorkspace(
      {
        tenantName: normalizedTenantName,
        communityName: normalizedCommunityName,
        firstBuilding: result.value,
      },
      scopeStore,
    );
    generationStore.clearDraft();
    emit("completed", created.building_id);
  } catch (error) {
    errorMessage.value = apiError(error, "初始化未完成，请稍后重试");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <view class="setup-flow" data-testid="community-setup-flow">
    <view class="setup-flow__heading">
      <view>
        <text class="setup-flow__title">创建你的第一个小区</text>
        <text class="setup-flow__description">小区、首栋楼和户号会一次保存，失败时不会留下半成品。</text>
      </view>
      <text class="setup-flow__progress">首次设置</text>
    </view>

    <view class="setup-flow__section">
      <text class="setup-flow__section-title">工作台信息</text>
      <AppFormField
        v-model="tenantName"
        label="物业组织名称"
        placeholder="例如：青禾物业服务"
        help="用于团队和成员协作。"
        :maxlength="100"
        :disabled="submitting"
        :error="fieldError('tenantName')"
      />
      <AppFormField
        v-model="communityName"
        label="小区名称"
        placeholder="例如：133小区"
        help="后续楼栋、商铺和车位都归属该小区。"
        :maxlength="100"
        :disabled="submitting"
        :error="fieldError('communityName')"
      />
    </view>

    <view class="setup-flow__section">
      <text class="setup-flow__section-title">首栋楼</text>
      <view class="setup-flow__grid">
        <AppFormField v-model="draft.name" label="楼栋名称" placeholder="如 123楼栋" :maxlength="50" :disabled="submitting" :error="fieldError('name')" />
        <AppFormField v-model="draft.unitCount" label="单元数" input-type="number" placeholder="如 2" :disabled="submitting" :error="fieldError('unitCount')" />
        <AppFormField v-model="draft.startFloor" label="起始楼层" placeholder="如 1" :disabled="submitting" :error="fieldError('startFloor')" />
        <AppFormField v-model="draft.highestFloor" label="最高楼层" placeholder="如 18" :disabled="submitting" :error="fieldError('highestFloor')" />
        <AppFormField v-model="draft.defaultRoomsPerFloor" label="每层户数" input-type="number" placeholder="如 4" :disabled="submitting" :error="fieldError('defaultRoomsPerFloor')" />
      </view>
    </view>

    <view class="setup-flow__section">
      <text class="setup-flow__section-title">特殊楼层和房号（可选）</text>
      <AppFormField v-model="refugeFloorsModel" label="避难层" placeholder="如 6、12，可留空" :disabled="submitting" :error="fieldError('refugeFloors')" />
      <AppFormField v-model="draft.skippedFloors" label="剔除层" placeholder="如 B1、3，可留空" :disabled="submitting" :error="fieldError('skippedFloors')" />
      <AppFormField v-model="excludedRoomsModel" label="剔除房号" placeholder="如 101、202，可留空" :disabled="submitting" :error="fieldError('excludedRoomNumbers')" />
    </view>

    <AppNotice
      v-if="errorMessage"
      tone="error"
      title="保存未完成"
      :description="errorMessage.includes(':') ? errorMessage.split(':').slice(1).join(':') : errorMessage"
    />

    <view class="setup-flow__actions">
      <AppButton variant="secondary" :disabled="submitting" :block="false" @click="cancel">取消</AppButton>
      <AppButton :loading="submitting" :disabled="submitting" :block="false" data-testid="save-community-setup" @click="save">保存并进入</AppButton>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.setup-flow {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

.setup-flow__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.setup-flow__heading > view,
.setup-flow__section {
  display: flex;
  flex-direction: column;
  gap: $spacing-1-5;
}

.setup-flow__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 750;
  line-height: 44rpx;
}

.setup-flow__description {
  display: block;
  margin-top: $spacing-half;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.setup-flow__progress {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
}

.setup-flow__section {
  padding-top: $spacing-1-5;
  border-top: 2rpx solid $color-border-subtle;
}

.setup-flow__section-title {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 700;
}

.setup-flow__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.setup-flow__actions {
  display: flex;
  justify-content: flex-end;
  gap: $spacing-1-5;
}

@media (max-width: 420px) {
  .setup-flow__grid {
    grid-template-columns: 1fr;
  }
}
</style>
