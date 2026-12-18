<script setup lang="ts">
import { computed, ref } from "vue";

import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import {
  developmentPanelCopy,
  developmentPersonaList,
  getDevelopmentPersona,
  type DevelopmentPersonaCode,
} from "@/pages/auth/login/development-personas";

defineProps<{
  submitting: boolean;
  disabled: boolean;
}>();

const emit = defineEmits<{
  submit: [code: DevelopmentPersonaCode];
}>();

// 与数据模块同一开关：生产构建里这段模板连同文案一起被摇掉
const developmentEntryEnabled =
  import.meta.env.VITE_APP_ENV === "development" &&
  import.meta.env.VITE_DEV_LOGIN_ENABLED === "true";

const copy = developmentPanelCopy;
const selectedCode = ref<DevelopmentPersonaCode>(developmentPersonaList()[0]?.value as DevelopmentPersonaCode);
const selectedPersona = computed(
  () => getDevelopmentPersona(selectedCode.value) ?? developmentPersonaList()[0] ?? {
    value: "" as DevelopmentPersonaCode,
    label: "",
    scope: "",
    description: "",
  },
);
const selectOptions = developmentPersonaList().map((persona) => ({
  value: persona.value,
  label: persona.label,
}));

function submit() {
  emit("submit", selectedCode.value);
}
</script>

<template>
  <view v-if="developmentEntryEnabled" class="development-login">
    <AppNotice
      tone="info"
      :title="copy.noticeTitle"
      :description="copy.noticeDescription"
    />

    <AppSelectField
      v-model="selectedCode"
      class="development-login__select"
      :label="copy.selectLabel"
      :options="selectOptions"
      :help="copy.selectHelp"
      :disabled="submitting"
    />

    <view class="development-login__summary">
      <view class="development-login__row">
        <text class="development-login__term">{{ copy.scopeLabel }}</text>
        <text class="development-login__value">{{ selectedPersona.scope }}</text>
      </view>
      <text class="development-login__description">
        {{ selectedPersona.description }}
      </text>
    </view>

    <AppButton
      class="development-login__action"
      :loading="submitting"
      :disabled="disabled"
      @click="submit"
    >
      {{ submitting ? copy.submittingLabel : copy.actionLabel }}
    </AppButton>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.development-login {
  display: flex;
  margin-top: $spacing-3;
  flex-direction: column;
}

.development-login__select {
  margin-top: $spacing-2;
}

.development-login__summary {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-1-5 $spacing-2;
  flex-direction: column;
  gap: $spacing-1;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.development-login__row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.development-login__term,
.development-login__value,
.development-login__description {
  font-size: $font-small;
  line-height: 38rpx;
}

.development-login__term {
  flex: 0 0 auto;
  color: $color-text-muted;
}

.development-login__value {
  color: $color-text-primary;
  font-weight: 600;
  text-align: right;
}

.development-login__description {
  color: $color-text-secondary;
}

.development-login__action {
  margin-top: $spacing-2;
}
</style>
