<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppGroupRow from "@/components/base/AppGroupRow.vue";
import AppGroupSection from "@/components/base/AppGroupSection.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appVersionLabel } from "@/config/app-info";
import { ROOM_MARK_CODES, roomMarkColor, roomMarkLabel } from "@/pages/building/model";
import { getSettings, updateSettings, type SettingsData } from "@/services/settings";
import { useBuildingGenerationStore } from "@/stores/building-generation";
import { useParkingDraftStore } from "@/stores/parking-draft";
import { useParkingStore } from "@/stores/parking";
import { useSessionStore } from "@/stores/session";
import { useShopsStore } from "@/stores/shops";
import { runtimeTokens } from "@/styles/tokens";
import { clearNonSecurityCache } from "@/utils/cache";

useProtectedPage();

const sessionStore = useSessionStore();
const buildingDraftStore = useBuildingGenerationStore();
const parkingDraftStore = useParkingDraftStore();
const parkingStore = useParkingStore();
const shopsStore = useShopsStore();
const loading = ref(true);
const saving = ref(false);
const clearing = ref(false);
const settings = ref<SettingsData | null>(null);
const inAppEnabled = ref(true);
const wechatEnabled = ref(false);
const errorMessage = ref("");
const successMessage = ref("");

const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !settings.value) return "error" as const;
  return null;
});

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError
    ? error.message
    : error instanceof Error
      ? error.message
      : fallback;
}

function hydrate(next: SettingsData) {
  settings.value = next;
  inAppEnabled.value = next.in_app_notifications_enabled;
  wechatEnabled.value = next.wechat_notifications_enabled;
}

async function load() {
  loading.value = true;
  errorMessage.value = "";
  try {
    hydrate(await getSettings());
  } catch (error) {
    errorMessage.value = errorText(error, "设置加载失败，请重试");
  } finally {
    loading.value = false;
  }
}

async function save() {
  if (!settings.value || saving.value) return;
  saving.value = true;
  errorMessage.value = "";
  successMessage.value = "";
  try {
    const updated = await updateSettings({
      version: settings.value.version,
      in_app_notifications_enabled: inAppEnabled.value,
      wechat_notifications_enabled: wechatEnabled.value,
    });
    hydrate(updated);
    successMessage.value = "通知偏好已保存。";
  } catch (error) {
    errorMessage.value = errorText(error, "设置保存失败，请重试");
  } finally {
    saving.value = false;
  }
}

async function clearCache() {
  if (clearing.value) return;
  const confirmation = await uni.showModal({
    title: "清理本地缓存",
    content: "将清除楼栋和车位草稿、筛选及页面缓存。不会退出登录，也不会撤销服务端会话。",
    confirmText: "清理缓存",
  });
  if (!confirmation.confirm) return;
  clearing.value = true;
  errorMessage.value = "";
  successMessage.value = "";
  try {
    const result = clearNonSecurityCache();
    buildingDraftStore.resetMemory();
    parkingDraftStore.resetMemory();
    parkingStore.reset();
    shopsStore.reset();
    successMessage.value = result.preservedSession
      ? `已清理 ${result.removedKeys.length} 项本地缓存，登录状态保持有效。`
      : `已清理 ${result.removedKeys.length} 项本地缓存，当前内存会话保持有效。`;
  } catch (error) {
    errorMessage.value = errorText(error, "缓存清理失败，请重试");
  } finally {
    clearing.value = false;
  }
}

function toggle(target: "in-app" | "wechat", event: unknown) {
  const checked = Boolean((event as { detail?: { value?: boolean } }).detail?.value);
  if (target === "in-app") inAppEnabled.value = checked;
  if (target === "wechat") wechatEnabled.value = checked;
}

onShow(load);
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="pageState"
    :state-title="pageState === 'loading' ? '正在加载设置' : '设置加载失败'"
    :state-description="errorMessage || '正在读取个人通知偏好。'"
    :state-action-label="pageState === 'error' ? '重新加载' : ''"
    @state-action="load"
  >
    <AppNotice
      v-if="successMessage"
      class="settings-notice"
      tone="success"
      title="操作完成"
      :description="successMessage"
      data-testid="settings-success"
    />
    <AppNotice
      v-if="errorMessage"
      class="settings-notice"
      tone="error"
      title="操作未完成"
      :description="errorMessage"
    />

    <!-- 标签数量会随业务扩展，这里只展示当前色板和名称，不写死数量。 -->
    <AppGroupSection title="户号标签颜色">
      <view
        class="settings-marks"
        data-testid="room-mark-catalog"
      >
        <view
          v-for="code in ROOM_MARK_CODES"
          :key="code"
          class="settings-mark"
        >
          <view class="settings-mark__swatch" :style="{ background: roomMarkColor(code) }" />
          <text class="settings-mark__label">{{ roomMarkLabel(code) }}</text>
        </view>
      </view>
    </AppGroupSection>

    <AppGroupSection title="消息与提醒">
      <AppGroupRow icon="bell-simple" title="站内消息" :sub="inAppEnabled ? '已开启 · 账单、欠费与到期提醒' : '已关闭'">
        <template #trailing>
          <switch
            :checked="inAppEnabled"
            :color="runtimeTokens.colorPrimary"
            data-testid="in-app-notifications"
            :disabled="saving"
            @change="toggle('in-app', $event)"
          />
        </template>
      </AppGroupRow>
      <AppGroupRow icon="chat-circle-text" title="微信通知" :sub="wechatEnabled ? '已开启 · 通过服务通知推送' : '已关闭'">
        <template #trailing>
          <switch
            :checked="wechatEnabled"
            :color="runtimeTokens.colorPrimary"
            data-testid="wechat-notifications"
            :disabled="saving"
            @change="toggle('wechat', $event)"
          />
        </template>
      </AppGroupRow>
    </AppGroupSection>

    <AppGroupSection title="数据与缓存">
      <AppGroupRow
        icon="x-circle"
        title="清理本地缓存"
        sub="草稿、筛选与页面缓存"
        :value="clearing ? '清理中…' : '清理'"
        interactive
        chevron
        test-id="clear-local-cache"
        @click="clearCache"
      />
      <AppGroupRow icon="identification-card" title="版本信息" :value="appVersionLabel" />
    </AppGroupSection>

    <AppButton class="settings-save" :loading="saving" data-testid="save-settings" @click="save">
      保存设置
    </AppButton>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.settings-notice { margin-bottom: $spacing-2; }
.settings-group { overflow: hidden; margin-bottom: $spacing-2; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; box-shadow: $shadow-segment; }
.settings-marks { display: grid; padding: 6rpx 24rpx 16rpx; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2rpx 12rpx; }
.settings-mark { display: flex; min-height: 56rpx; padding: 6rpx 4rpx; align-items: center; gap: 10rpx; }
.settings-mark__swatch { width: 26rpx; height: 26rpx; flex: 0 0 auto; border-radius: 50%; }
.settings-mark__label { color: $color-text-secondary; font-size: $font-small; }
.settings-row switch { display: flex; min-width: 57px; min-height: 44px; flex: 0 0 auto; align-items: center; justify-content: center; }
.settings-save { margin: $spacing-2 0; }
.settings-group-row switch { min-width: 57px; min-height: 44px; }

@media (max-width: 360px) {
  .settings-row { padding-right: $spacing-1-5; padding-left: $spacing-1-5; gap: $spacing-1; }
  .settings-row__icon { width: 60rpx; height: 60rpx; }
}
</style>
