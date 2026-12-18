<script setup lang="ts">
import AssetStatusTag from "@/components/assets/AssetStatusTag.vue";
import AppIconButton from "@/components/base/AppIconButton.vue";
import {
  ASSET_STATUS_LABELS,
  PARKING_LOCATION_LABELS,
  assetStatusTone,
} from "@/domain/assets/presentation";
import type { ParkingLedgerSummary } from "@/domain/assets/types";

defineProps<{ ledger: ParkingLedgerSummary }>();
const emit = defineEmits<{ open: []; edit: [] }>();
</script>

<template>
  <view class="ledger-row">
    <button class="ledger-main" @click="emit('open')">
      <view class="ledger-head">
        <text class="ledger-title">{{ ledger.ledgerName }}</text>
        <AssetStatusTag
          :label="ASSET_STATUS_LABELS[ledger.assetStatus]"
          :tone="assetStatusTone(ledger.assetStatus)"
        />
      </view>
      <text class="ledger-meta">
        {{ PARKING_LOCATION_LABELS[ledger.locationType] }} · {{ ledger.floors.length }} 层 ·
        {{ ledger.floors.flatMap((floor) => floor.zones).length }} 个分区
      </text>
      <text class="ledger-meta ledger-meta--strong">
        {{ ledger.totalCount }} 个车位 · 已登记 {{ ledger.registeredCount }} · 空位
        {{ ledger.vacantCount }} · 欠费 {{ ledger.overdueCount }}
      </text>
      <view class="ledger-progress">
        <view
          class="ledger-progress-fill"
          :style="{ width: `${ledger.totalCount ? Math.round((ledger.registeredCount / ledger.totalCount) * 100) : 0}%` }"
        />
      </view>
    </button>
    <AppIconButton
      class="ledger-edit"
      label="编辑车库"
      name="edit"
      @click="emit('edit')"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.ledger-row { display: flex; align-items: center; gap: 10rpx; min-height: 174rpx; border-bottom: 1rpx solid $color-border; }
.ledger-row:last-child { border-bottom: 0; }
.ledger-main { flex: 1; min-width: 0; margin: 0; padding: 22rpx 0; text-align: left; line-height: 1.45; background: transparent; }
.ledger-head { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.ledger-title { overflow: hidden; font-size: 29rpx; font-weight: 750; text-overflow: ellipsis; white-space: nowrap; }
.ledger-meta { display: block; margin-top: 7rpx; color: $color-text-tertiary; font-size: 22rpx; }
.ledger-meta--strong { color: $color-text-secondary; font-weight: 600; }
.ledger-progress { height: 8rpx; margin-top: 12rpx; overflow: hidden; background: $color-border; border-radius: 999rpx; }
.ledger-progress-fill { height: 100%; background: $color-primary; border-radius: inherit; }
.ledger-edit { flex: 0 0 $control-hit-min; }
</style>
