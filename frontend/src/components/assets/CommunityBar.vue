<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";
import { useScopeStore } from "@/stores/scope";

defineProps<{ showSwitch?: boolean }>();
const scopeStore = useScopeStore();

function switchCommunity() {
  uni.reLaunch({ url: "/pages/onboarding/scopes/index" });
}
</script>

<template>
  <view class="community-bar">
    <view class="community-main">
      <AppIcon name="community" size="sm" />
      <text class="community-name">{{ scopeStore.displayCommunityName }}</text>
    </view>
    <button v-if="showSwitch" class="switch-button" @click="switchCommunity">
      切换小区
      <AppIcon name="chevron-right" size="xs" />
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.community-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  min-height: $control-hit-min;
  margin-bottom: 18rpx;
}

.community-main,
.switch-button {
  display: flex;
  align-items: center;
  gap: 8rpx;
}

.community-name {
  font-size: 24rpx;
  font-weight: 650;
}

.switch-button {
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 4rpx 0 16rpx;
  color: $color-primary;
  font-size: 23rpx;
  font-weight: 650;
  line-height: $control-hit-min;
  background: transparent;
}
</style>
