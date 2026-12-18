<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";

import BottomActionBar from "@/pages/parking-extra/components/BottomActionBar.vue";
import CommunityBar from "@/components/assets/CommunityBar.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNumberStepper from "@/components/base/AppNumberStepper.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import { createParkingSpaceNo } from "@/domain/assets/rules";
import type { ParkingFloorConfig } from "@/domain/assets/types";
import { deleteParkingLedger } from "@/services/parking";
import { showOperationError } from "@/utils/feedback";
import { useAssetContextStore } from "@/stores/asset-context";
import { useParkingDraftStore } from "@/stores/parking-draft";
import { useParkingLedgerSignalStore } from "@/stores/parking-ledgers";
import { useScopeStore } from "@/stores/scope";
import { parkingLedgerFormTitle } from "./title";
import { validateParkingLedgerDraft } from "./validate";

useProtectedPage();
const { repository } = useAssetRepository();
const contextStore = useAssetContextStore();
const draftStore = useParkingDraftStore();
const ledgerSignal = useParkingLedgerSignalStore();
const scopeStore = useScopeStore();
const vip = useVipAccess();
const loading = ref(false);
const deleting = ref(false);
const loadFailed = ref(false);
const errorMessage = ref("");
const ledgerId = ref<string>();
const tipOpen = ref(false);
const isEdit = computed(() => Boolean(ledgerId.value));
const canDelete = computed(
  () => !loadFailed.value && scopeStore.hasPermission("parking.delete"),
);

const totalSpaces = computed(() => draftStore.draft.floors.reduce((total, floor) => total + floor.zones.reduce((sum, zone) => sum + zone.count, 0), 0));
const totalZones = computed(() => draftStore.draft.floors.reduce((total, floor) => total + floor.zones.length, 0));
const pageTitle = computed(() => parkingLedgerFormTitle(ledgerId.value ? "edit" : "create"));

const exampleRange = computed(() => {
  const floor = draftStore.draft.floors[0];
  const zone = floor?.zones[0];
  if (!floor || !zone) return null;
  const start = draftStore.draft.startNo;
  const count = Math.max(1, zone.count);
  return {
    first: createParkingSpaceNo(floor.floorNo, zone.zoneCode, start, draftStore.draft.padding),
    last: createParkingSpaceNo(floor.floorNo, zone.zoneCode, start + count - 1, draftStore.draft.padding),
  };
});

async function loadLedger(id: string) {
  const ledger = await repository.value.getParkingLedger(id);
  draftStore.replaceDraft({
    ledgerId: ledger.id,
    ledgerName: ledger.ledgerName,
    locationType: ledger.locationType,
    floors: ledger.floors,
    startNo: ledger.numberingRule.startNo,
    padding: ledger.numberingRule.padding,
    version: ledger.version,
  });
}

onLoad(async (query) => {
  const id = typeof query?.id === "string" ? query.id : undefined;
  const redirect = id ? `/pages/parking-extra/ledger-form/index?id=${encodeURIComponent(id)}` : "/pages/parking-extra/ledger-form/index";
  if (id) ledgerId.value = id;
  uni.setNavigationBarTitle({ title: pageTitle.value });
  if (!(await vip.guardScene("parking", redirect))) return;
  if (!id) {
    draftStore.resetDraft();
    return;
  }
  loading.value = true;
  loadFailed.value = false;
  try {
    await loadLedger(id);
  } catch (error) {
    // 读不到车库就静默留在初始草稿，会出现「编辑车库但名称是空的」，
    // 接着删除还会拿 version=1 去撞版本冲突；这里必须把真实原因说出来。
    const message = getAssetErrorMessage(error);
    loadFailed.value = true;
    draftStore.resetDraft();
    errorMessage.value = message;
    showOperationError(message, "车库读取失败");
  } finally {
    loading.value = false;
  }
});

function addFloor() {
  const index = draftStore.draft.floors.length + 1;
  const hasGroundFloors = draftStore.draft.floors.some((floor) => /^G/i.test(floor.floorNo.trim()));
  const hasUndergroundFloors = draftStore.draft.floors.some((floor) => /^B/i.test(floor.floorNo.trim()));
  const prefix = hasGroundFloors && !hasUndergroundFloors ? "G" : "B";
  const floorNo = `${prefix}${index}`;
  draftStore.draft.floors.push({ floorNo, zones: [{ zoneCode: "A", count: 50 }] });
}

function removeFloor(index: number) {
  if (draftStore.draft.floors.length <= 1) return;
  draftStore.draft.floors.splice(index, 1);
}

function addZone(floor: ParkingFloorConfig) {
  floor.zones.push({ zoneCode: String.fromCharCode(65 + floor.zones.length), count: 50 });
}

function removeZone(floor: ParkingFloorConfig, index: number) {
  if (floor.zones.length > 1) floor.zones.splice(index, 1);
}

function updateCount(floorIndex: number, zoneIndex: number, value: string | number) {
  const zone = draftStore.draft.floors[floorIndex]?.zones[zoneIndex];
  if (zone) zone.count = Math.max(1, Number(value) || 1);
}

function showFormError(message: string) {
  errorMessage.value = message;
  uni.showToast({ title: message, icon: "none" });
}

function locationTypeFromFloors(): "underground" | "ground" | "mixed" {
  const hasGroundFloors = draftStore.draft.floors.some((floor) => /^G/i.test(floor.floorNo.trim()));
  const hasUndergroundFloors = draftStore.draft.floors.some((floor) => /^B/i.test(floor.floorNo.trim()));
  if (hasGroundFloors && hasUndergroundFloors) return "mixed";
  return hasGroundFloors ? "ground" : "underground";
}

function validate(): boolean {
  errorMessage.value = "";
  const message = validateParkingLedgerDraft(
    draftStore.draft,
    ledgerId.value ? "edit" : "create",
  );
  if (!message) return true;
  showFormError(message);
  return false;
}

async function save() {
  if (loading.value) return;
  if (loadFailed.value) {
    showFormError("车库信息未读取成功，请返回车位列表重新进入");
    return;
  }
  if (!validate()) return;
  loading.value = true;
  try {
    const saved = await repository.value.saveParkingLedger({
      ledgerName: draftStore.draft.ledgerName.trim(),
      locationType: locationTypeFromFloors(),
      floors: draftStore.draft.floors,
      numberingRule: { startNo: draftStore.draft.startNo, padding: draftStore.draft.padding },
      assetStatus: "active",
      ...(draftStore.draft.version === undefined ? {} : { version: draftStore.draft.version }),
    }, ledgerId.value);
    if (!ledgerId.value) {
      await repository.value.generateParkingSpaces(saved.id, {
        idempotencyKey: `local-${saved.id}`,
        floors: draftStore.draft.floors,
        numberingRule: { startNo: draftStore.draft.startNo, padding: draftStore.draft.padding },
      });
    }
    draftStore.resetDraft();
    if (ledgerId.value) {
      ledgerSignal.markDirty();
    } else {
      ledgerSignal.markDirty(saved.id);
    }
    uni.showToast({ title: ledgerId.value ? "车库已保存" : "车位已生成", icon: "success" });
    setTimeout(() => {
      if (ledgerId.value || getCurrentPages().length > 1) {
        uni.navigateBack();
        return;
      }
      uni.redirectTo({ url: `/pages/parking/layout/index?id=${encodeURIComponent(saved.id)}` });
    }, 350);
  } catch (error) {
    // 楼层号/区域代号与同小区已有车库冲突这类服务端判定，弹窗保证一定被看到。
    const message = getAssetErrorMessage(error);
    errorMessage.value = message;
    showOperationError(message);
  } finally {
    loading.value = false;
  }
}

function cancel() {
  if (loading.value) return;
  draftStore.resetDraft();
  uni.navigateBack();
}

async function confirmDelete() {
  if (deleting.value || loading.value || !ledgerId.value) return;
  if (loadFailed.value) {
    showOperationError("车库信息未读取成功，无法删除。请返回车位列表后重试。", "删除车库");
    return;
  }
  // 没有版本号说明车库没读进来（草稿还是初始值）：拿 1 去删只会撞版本冲突，
  // 而且报错看不出是版本问题，所以这里先拦住并说清怎么做。
  if (draftStore.draft.version === undefined) {
    const message = "车库信息未读取成功，无法删除。请返回车位列表，重新进入编辑页后再试。";
    errorMessage.value = message;
    showOperationError(message, "删除车库");
    return;
  }
  const confirmed = await uni.showModal({
    title: "删除车库",
    content: "车库及其楼层、分区、车位和登记关系将一并删除，不可恢复。",
    editable: true,
    placeholderText: "请输入删除原因（至少 2 个字符）",
    confirmText: "确认删除",
    confirmColor: "#c9363d",
  });
  if (!confirmed.confirm) return;
  const reason = (confirmed.content ?? "").trim();
  if (reason.length < 2) {
    uni.showToast({ title: "请填写至少 2 个字符的删除原因", icon: "none" });
    return;
  }
  deleting.value = true;
  try {
    await deleteParkingLedger(ledgerId.value, {
      version: draftStore.draft.version,
      reason,
    });
    uni.showToast({ title: "车库已删除", icon: "success" });
    draftStore.resetDraft();
    ledgerSignal.markDirty();
    setTimeout(() => uni.switchTab({ url: "/pages/parking/index" }), 350);
  } catch (error) {
    // 删除失败多为版本冲突（别处改过这个车库）：弹窗给出服务端原因，并在重进页面前先刷新草稿版本。
    const message = getAssetErrorMessage(error);
    errorMessage.value = message;
    showOperationError(message, "删除车库失败");
    try {
      await loadLedger(ledgerId.value);
    } catch {
      // 刷新失败就保持原样，用户仍可返回列表
    }
  } finally {
    deleting.value = false;
  }
}
</script>

<template>
  <view class="asset-page asset-page--with-actions">
    <CommunityBar />
    <view class="asset-form-card">
      <view class="asset-form-row"><text class="asset-label">车库名称 <text class="asset-required">*</text></text><input v-model="draftStore.draft.ledgerName" class="asset-input" placeholder="如 地下停车场" :maxlength="60" /></view>
    </view>

    <view v-if="isEdit" class="form-tip form-tip--edit" data-testid="ledger-form-structure-notice">
      <text class="form-tip__summary">车库结构（楼层与分区）暂不支持修改；如需调整，可删除车库后重新创建。</text>
    </view>
    <view v-else class="form-tip" role="button" :aria-expanded="tipOpen ? 'true' : 'false'" data-testid="ledger-form-tip" @click="tipOpen = !tipOpen">
      <text class="form-tip__summary">按 楼层 → 区域 → 车位数 填写</text>
      <text class="form-tip__link">示例 ›</text>
    </view>
    <view v-if="tipOpen && !isEdit" class="form-tip-detail" data-testid="ledger-form-tip-detail">
      <text>每层先填楼层号，再按分区填区域代号与车位数；车位编号由楼层、区域与序号自动生成（见下方编号示例）。</text>
    </view>

    <view class="section-heading"><text class="asset-section-title">楼层与区域</text><button v-if="!isEdit" class="pill-action add-floor" data-testid="ledger-form-add-floor" @click="addFloor"><AppIcon name="add" size="sm" />增加楼层</button></view>
    <view class="asset-form-card floor-list">
      <view v-for="(floor, floorIndex) in draftStore.draft.floors" :key="floor.floorNo" class="floor-card">
        <view class="floor-card__heading">
          <text class="floor-card__badge">楼层 {{ floorIndex + 1 }}</text>
          <button v-if="!isEdit" class="remove-floor" :disabled="draftStore.draft.floors.length <= 1" :aria-label="`删除楼层 ${floor.floorNo}`" data-testid="ledger-form-remove-floor" @click="removeFloor(floorIndex)"><AppIcon name="close" size="sm" /></button>
        </view>
        <view class="floor-card__field"><text class="field-label">楼层号</text><input v-model="floor.floorNo" class="asset-input" :class="{ 'asset-input--disabled': isEdit }" placeholder="如 B1" :disabled="isEdit" /></view>
        <view class="zone-list">
          <view v-for="(zone, zoneIndex) in floor.zones" :key="zone.zoneCode" class="zone-block">
            <view class="zone-row"><text class="field-label">区域代号</text><input v-model="zone.zoneCode" class="asset-input" :class="{ 'asset-input--disabled': isEdit }" placeholder="如 A" :disabled="isEdit" /><button v-if="!isEdit" class="remove-zone" :disabled="floor.zones.length <= 1" :aria-label="`删除区域 ${zone.zoneCode}`" data-testid="ledger-form-remove-zone" @click="removeZone(floor, zoneIndex)"><AppIcon name="close" size="sm" /></button></view>
            <view class="zone-row zone-row--count"><text class="field-label">车位数</text><AppNumberStepper :value="zone.count" :min="1" :max="500" :disabled="isEdit" :label="`${floor.floorNo}-${zone.zoneCode} 车位数量`" @change="updateCount(floorIndex, zoneIndex, $event)" /></view>
          </view>
          <button v-if="!isEdit" class="add-zone" data-testid="ledger-form-add-zone" @click="addZone(floor)"><AppIcon name="add" size="sm" />增加区域</button>
        </view>
      </view>
    </view>
    <view class="total-card" data-testid="ledger-form-total">
      <view class="total-card__main"><text>预计生成</text><text class="total-card__count"><text class="total-card__num">{{ totalSpaces }}</text> 个车位</text></view>
      <text class="total-card__example">{{ draftStore.draft.floors.length }} 个楼层 · {{ totalZones }} 个分区</text>
      <text v-if="exampleRange && !isEdit" class="total-card__example">编号示例　{{ exampleRange.first }} ~ {{ exampleRange.last }}</text>
    </view>
    <view v-if="!isEdit" class="rule-card">
      <text class="rule-card__title">编号规则：楼层-区域-序号</text>
      <text class="rule-card__desc">序号按区域独立编号；相同编号已存在时保存会提示，不会重复生成。</text>
    </view>
    <text v-if="errorMessage" class="asset-error">{{ errorMessage }}</text>
    <BottomActionBar
      :actions="[
        { label: '取消', type: 'secondary' as const },
        ...(isEdit && canDelete ? [{ label: '删除车库', type: 'danger' as const, loading: deleting }] : []),
        { label: '保存', type: 'primary' as const, loading, disabled: loadFailed || !contextStore.can('parking.write') },
      ]"
      @action="$event === 0 ? cancel() : $event === 1 && isEdit && canDelete ? confirmDelete() : save()"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.asset-form-card { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-2; }
.asset-form-row { display: flex; flex-direction: column; gap: $spacing-1; }
.asset-label { color: $color-text-primary; font-size: $font-small; font-weight: 650; }
.asset-required { color: $color-error; }

.form-tip { display: flex; margin-top: $spacing-2; padding: $spacing-1-5 $spacing-2; align-items: center; justify-content: space-between; background: $color-primary-soft; border: 2rpx solid $color-primary-border; border-radius: $radius-control; }
.form-tip--edit { background: $color-surface-warm; border-color: $color-border; }
.form-tip--edit .form-tip__summary { color: $color-text-secondary; }
.form-tip__summary { color: $color-text-secondary; font-size: $font-caption; }
.form-tip__link { color: $color-primary-text; font-size: $font-caption; font-weight: 800; }
.form-tip-detail { margin-top: $spacing-1; padding: $spacing-1-5 $spacing-2; color: $color-text-secondary; background: $color-primary-soft; border: 2rpx solid $color-primary-border; border-radius: $radius-control; font-size: $font-caption; line-height: 34rpx; }

.section-heading { display: flex; margin-top: $spacing-2; padding: 0 2rpx $spacing-1; align-items: center; justify-content: space-between; border-bottom: 2rpx solid $color-border; }
.asset-section-title { display: block; color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.add-floor { min-height: 56rpx; padding: 0 $spacing-1-5; }
.floor-list { gap: $spacing-1; }
.floor-card { padding: $spacing-1 0 $spacing-1-5; border-bottom: 1rpx solid $color-border-subtle; }
.floor-card:last-child { border-bottom: 0; }
.floor-card__heading { display: flex; min-height: $touch-min; align-items: center; justify-content: space-between; gap: $spacing-1; }
.floor-card__badge { padding: 4rpx 12rpx; color: $color-primary-text; background: $color-primary-soft; border-radius: 8rpx; font-size: $font-caption; font-weight: 800; }
.floor-card__field { display: flex; align-items: center; gap: $spacing-1; margin-top: $spacing-half; }
.field-label { flex: 0 0 108rpx; color: $color-text-secondary; font-size: $font-caption; font-weight: 650; }

.remove-floor, .remove-zone { display: flex; width: $touch-min; min-width: $touch-min; height: 56rpx; min-height: 56rpx; margin: 0; padding: 0; align-items: center; justify-content: center; color: $color-text-muted; background: transparent; border: 0; }
.remove-floor::after, .remove-zone::after { border: 0; }
.remove-zone { width: 72rpx; min-width: 72rpx; }

.zone-block { display: flex; flex-direction: column; gap: $spacing-1; }
.zone-list { display: flex; margin: $spacing-1 0 0; padding: 0 0 $spacing-1-5 $spacing-1-5; flex-direction: column; gap: $spacing-1-5; border-left: 2rpx solid $color-border-subtle; }
.zone-row { display: flex; align-items: center; gap: $spacing-1; }
.zone-row .asset-input { flex: 1; min-width: 0; }
.zone-row--count { justify-content: space-between; }
.add-zone { display: flex; min-height: 56rpx; padding: 0 $spacing-1-5; align-items: center; justify-content: center; gap: $spacing-half; color: $color-primary-text; background: transparent; border: 2rpx dashed $color-primary-border; border-radius: 999rpx; font-size: $font-caption; font-weight: 800; }
.add-zone::after { border: 0; }

.total-card { display: flex; margin-top: $spacing-2; padding: $spacing-1-5; flex-direction: column; gap: $spacing-half; color: $color-text-secondary; background: $color-surface; border: 2rpx solid $color-primary-border; border-radius: $radius-control; font-size: $font-small; }
.total-card__main { display: flex; align-items: center; justify-content: space-between; }
.total-card__count { color: $color-text-secondary; }
.total-card__num { color: $color-primary-text; font-size: $font-body-large; font-weight: 750; }
.total-card__example { color: $color-text-muted; font-size: $font-caption; }

.rule-card { display: flex; margin-top: $spacing-1; padding: $spacing-1-5 $spacing-2; flex-direction: column; gap: $spacing-half; background: $color-primary-soft; border: 2rpx solid $color-primary-border; border-radius: $radius-control; }
.rule-card__title { color: $color-primary-text; font-size: $font-caption; font-weight: 750; }
.rule-card__desc { color: $color-text-muted; font-size: $font-caption; }

.asset-error { display: block; margin-top: $spacing-1; color: $color-error; font-size: $font-small; }
@media (max-width: 440px) { .zone-row { flex-wrap: wrap; }.zone-row--count { justify-content: flex-start; }.zone-row--count .field-label { flex-basis: 100%; } }
</style>
