<script setup lang="ts">
import type { LegalSection } from "@/types/legal";

defineProps<{
  title: string;
  version: string;
  updatedAt: string;
  intro: string;
  sections: readonly LegalSection[];
}>();
</script>

<template>
  <view class="legal-page">
    <view class="legal-hero">
      <text class="title">{{ title }}</text>
      <text class="intro">{{ intro }}</text>
      <view class="version-row">
        <text>版本 {{ version }}</text>
        <text>更新于 {{ updatedAt }}</text>
      </view>
    </view>

    <view class="section-list">
      <view v-for="section in sections" :key="section.id" class="section-card">
        <text class="section-title">{{ section.title }}</text>
        <text
          v-for="(paragraph, index) in section.paragraphs"
          :key="`${section.id}-${index}`"
          class="paragraph"
        >
          {{ paragraph }}
        </text>
      </view>
    </view>

    <text class="footer-note">
      当前为第一版开发协议文本，上线前仍需产品、法务和微信平台要求复核。
    </text>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.legal-page {
  min-height: 100vh;
  min-height: 100dvh;
  padding: 28rpx 28rpx calc(64rpx + constant(safe-area-inset-bottom));
  padding: 28rpx 28rpx calc(64rpx + env(safe-area-inset-bottom));
  background: $color-background;
}

.legal-hero {
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

.legal-hero {
  display: flex;
  padding: 36rpx;
  flex-direction: column;
  gap: 14rpx;
}

.title {
  font-size: 42rpx;
  font-weight: 750;
}

.intro,
.paragraph {
  color: $color-text-secondary;
  font-size: 25rpx;
  line-height: 1.75;
}

.version-row {
  display: flex;
  margin-top: 10rpx;
  justify-content: space-between;
  gap: 20rpx;
  color: $color-text-muted;
  font-size: 21rpx;
}

.section-list {
  display: flex;
  margin-top: 22rpx;
  flex-direction: column;
  gap: 18rpx;
}

.section-card {
  display: flex;
  padding: 30rpx;
  flex-direction: column;
  gap: 14rpx;
  border-bottom: 1rpx solid $color-border;
}

.section-title {
  font-size: 29rpx;
  font-weight: 700;
}

.footer-note {
  display: block;
  margin: 30rpx 12rpx 0;
  color: $color-text-muted;
  font-size: 21rpx;
  line-height: 1.6;
  text-align: center;
}
</style>
