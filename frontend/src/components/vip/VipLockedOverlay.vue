<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import AppIcon from "@/components/base/AppIcon.vue";
import { useVipAccess } from "@/composables/useVipAccess";
import { appConfig } from "@/config/env";
import type { VipScene } from "@/domain/subscription/types";

const props = withDefaults(
  defineProps<{
    scene: VipScene;
    /** 点击卡片后的回跳地址，默认回到当前页。 */
    redirect?: string;
    /** 覆盖默认提示文案。 */
    label?: string;
    /** H5 是否给底部原生 tabBar 留出空间；详情页等非 Tab 页传 false。 */
    reserveTabBar?: boolean;
  }>(),
  { redirect: "", label: "", reserveTabBar: true },
);

const vip = useVipAccess();
const vipEnabled = appConfig.vipEnabled;
/** 摘要没加载完之前不下"新人"结论：宁可说需要开通，也不要错发首月免费。 */
const summaryLoaded = ref(false);

onMounted(async () => {
  if (!vipEnabled) return;
  try {
    await vip.refresh();
  } catch {
    // 读不到就按老用户口径展示，写操作仍由服务端兜底
  } finally {
    summaryLoaded.value = true;
  }
});

/**
 * 未开通时的提示：新人给"首月免费"的领取入口，老用户只说清楚需要开通。
 * 新人的判定口径在 subscription store 里，这里不另立一套。
 */
const message = computed(() => {
  if (props.label) return props.label;
  if (summaryLoaded.value && vip.isNewUser.value) return "新人首月免费，点击领取";
  return "开通VIP后可使用";
});

function openBenefits() {
  vip.openBenefits(props.scene, props.redirect || undefined);
}
</script>

<template>
  <view
    v-if="vipEnabled"
    class="vip-lock"
    :class="{ 'vip-lock--with-tab-bar': props.reserveTabBar }"
    data-testid="vip-locked-overlay"
  >
    <!-- 未开通时保留原页面内容，压一层半透明渐变；H5 额外做轻模糊，小程序退回纯半透明 -->
    <view class="vip-lock__default" aria-hidden="true">
      <view class="vip-lock__orb vip-lock__orb--one" />
      <view class="vip-lock__orb vip-lock__orb--two" />
      <view class="vip-lock__orb vip-lock__orb--three" />
      <AppIcon class="vip-lock__watermark" name="crown-simple" tone="inverse" :size="220" decorative />
      <text class="vip-lock__brand">VIP</text>
    </view>
    <!-- 半透明暗色蒙版：内容仍可见但不能操作 -->
    <view class="vip-lock__ghost" aria-hidden="true" />
    <button class="vip-lock__card" :aria-label="message" @click="openBenefits">
      <view class="vip-lock__icon" aria-hidden="true">
        <AppIcon name="crown-simple" tone="inverse" :size="60" decorative />
      </view>
      <text class="vip-lock__text">{{ message }}</text>
    </button>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

/* 覆盖整个页面内容区（小区切换、统计卡、筛选行、列表都要压暗），
   不只是列表。小程序里页面区域本来就排除原生导航与 tabbar，H5 需要自己减掉 tabbar。 */
.vip-lock {
  position: fixed;
  z-index: 1001;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: $spacing-2;
}

/* #ifdef H5 */
.vip-lock {
  /* 让开 H5 自定义导航标题栏，保证“商铺 / 车位详情”和返回键始终可见 */
  top: 50px;
  bottom: 0;
}

.vip-lock--with-tab-bar {
  bottom: calc(50px + constant(safe-area-inset-bottom));
  bottom: calc(50px + env(safe-area-inset-bottom));
}
/* #endif */

.vip-lock__default {
  position: absolute;
  inset: 0;
  overflow: hidden;
  background: linear-gradient(
    160deg,
    rgba(36, 26, 44, 0.55) 0%,
    rgba(58, 35, 48, 0.42) 52%,
    rgba(27, 19, 23, 0.6) 100%
  );
  /* #ifdef H5 */
  backdrop-filter: blur(2px);
  -webkit-backdrop-filter: blur(2px);
  /* #endif */
}

.vip-lock__orb {
  position: absolute;
  border-radius: 50%;
  filter: blur(48rpx);
  opacity: 0.45;
}

.vip-lock__orb--one {
  top: -16%;
  left: -24%;
  width: 88vw;
  height: 88vw;
  background: radial-gradient(circle, rgba(196, 120, 255, 0.55), transparent 68%);
}

.vip-lock__orb--two {
  right: -28%;
  bottom: -10%;
  width: 92vw;
  height: 92vw;
  background: radial-gradient(circle, rgba(255, 142, 92, 0.42), transparent 68%);
}

.vip-lock__orb--three {
  top: 34%;
  left: 18%;
  width: 54vw;
  height: 54vw;
  background: radial-gradient(circle, rgba(90, 190, 255, 0.32), transparent 68%);
}

.vip-lock__watermark {
  position: absolute;
  right: 8%;
  bottom: 18%;
  opacity: 0.12;
}

.vip-lock__brand {
  position: absolute;
  top: 14%;
  left: 8%;
  color: rgba(255, 255, 255, 0.08);
  font-size: 180rpx;
  font-weight: 900;
  letter-spacing: 10rpx;
  line-height: 1;
}

.vip-lock__ghost {
  position: absolute;
  inset: 0;
  background: rgba(22, 16, 20, 0.16);
}

.vip-lock__card {
  position: relative;
  display: flex;
  width: 100%;
  max-width: 560rpx;
  min-height: 200rpx;
  margin: 0;
  padding: $spacing-3 $spacing-2;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: $spacing-1-5;
  text-align: center;
  background: rgba(38, 28, 25, 0.92);
  border: 2rpx solid rgba(255, 255, 255, 0.16);
  border-radius: $radius-xl;
  box-shadow: 0 24rpx 64rpx rgba(0, 0, 0, 0.35);
}

.vip-lock__card::after {
  border: 0;
}

.vip-lock__icon {
  display: flex;
  width: 100rpx;
  height: 100rpx;
  align-items: center;
  justify-content: center;
  color: #f5c451;
}

.vip-lock__text {
  color: #fff;
  font-size: $font-body-large;
  font-weight: 800;
  line-height: 46rpx;
}
</style>
