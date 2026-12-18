<script setup lang="ts">
import { computed } from "vue";

import type { StatisticsFilterOptions, StatisticsFilters } from "@/services/statistics";

type PickerChangeEvent = { detail: { value: number | string } };

const props = defineProps<{ filters: StatisticsFilters; options: StatisticsFilterOptions; loading?: boolean }>();
const emit = defineEmits<{ change: [filters: Partial<StatisticsFilters>] }>();
const defaultMonth = new Date().getMonth() + 1;

const buildings = computed(() => [{ id: "", label: "全部楼栋" }, ...props.options.buildings]);
const ledgers = computed(() => [{ id: "", label: "全部车库" }, ...props.options.parking_ledgers]);
const dataTypes = computed(() => props.options.data_types.map((value) => ({ value, label: { all: "全部", structure: "楼栋", property_fee: "物业费", shop: "商铺", shop_fee: "商铺缴费", parking: "车位", utilities: "水电费" }[value] })));
const yearIndex = computed(() => Math.max(0, props.options.years.indexOf(props.filters.year)));
const buildingIndex = computed(() => Math.max(0, buildings.value.findIndex((item) => item.id === (props.filters.building_id ?? ""))));
const ledgerIndex = computed(() => Math.max(0, ledgers.value.findIndex((item) => item.id === (props.filters.parking_ledger_id ?? ""))));
const dataTypeIndex = computed(() => Math.max(0, dataTypes.value.findIndex((item) => item.value === props.filters.data_type)));
const months = Array.from({ length: 12 }, (_, index) => ({ value: index + 1, label: `${index + 1}月` }));
const monthIndex = computed(() => Math.max(0, months.findIndex((item) => item.value === (props.filters.month ?? defaultMonth))));
function indexOf(event: PickerChangeEvent): number { return Number(event.detail.value); }
function changeYear(event: PickerChangeEvent): void { const value = props.options.years[indexOf(event)]; if (value !== undefined) emit("change", { year: value }); }
function changeBuilding(event: PickerChangeEvent): void { const value = buildings.value[indexOf(event)]; if (value) emit("change", { building_id: value.id || undefined }); }
function changeLedger(event: PickerChangeEvent): void { const value = ledgers.value[indexOf(event)]; if (value) emit("change", { parking_ledger_id: value.id || undefined }); }
function changeDataType(event: PickerChangeEvent): void { const value = dataTypes.value[indexOf(event)]; if (value) emit("change", { data_type: value.value }); }
function changeMonth(event: PickerChangeEvent): void { const value = months[indexOf(event)]; if (value) emit("change", { month: value.value }); }
</script>

<template>
  <view class="filter-panel">
    <view class="filter-panel__title-row"><text class="filter-panel__title">筛选条件</text><text v-if="loading" class="filter-panel__loading">更新中…</text></view>
    <view class="filter-grid">
      <view class="filter-field"><text class="filter-field__label">年份</text><picker mode="selector" :range="options.years" :value="yearIndex" :disabled="loading" @change="changeYear"><view class="filter-picker"><text>{{ filters.year }}年</text><text>⌄</text></view></picker></view>
      <view class="filter-field"><text class="filter-field__label">月份</text><picker mode="selector" :range="months" range-key="label" :value="monthIndex" :disabled="loading" @change="changeMonth"><view class="filter-picker"><text>{{ filters.month ?? defaultMonth }}月</text><text>⌄</text></view></picker></view>
      <view class="filter-field"><text class="filter-field__label">楼栋</text><picker mode="selector" :range="buildings" range-key="label" :value="buildingIndex" :disabled="loading" @change="changeBuilding"><view class="filter-picker"><text>{{ buildings[buildingIndex]?.label }}</text><text>⌄</text></view></picker></view>
      <view class="filter-field"><text class="filter-field__label">车库</text><picker mode="selector" :range="ledgers" range-key="label" :value="ledgerIndex" :disabled="loading" @change="changeLedger"><view class="filter-picker"><text>{{ ledgers[ledgerIndex]?.label }}</text><text>⌄</text></view></picker></view>
      <view class="filter-field"><text class="filter-field__label">数据类型</text><picker mode="selector" :range="dataTypes" range-key="label" :value="dataTypeIndex" :disabled="loading" @change="changeDataType"><view class="filter-picker"><text>{{ dataTypes[dataTypeIndex]?.label ?? '全部' }}</text><text>⌄</text></view></picker></view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.filter-panel { padding: 28rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.filter-panel__title-row { display: flex; align-items: center; justify-content: space-between; margin-bottom: 22rpx; }
.filter-panel__title { color: $color-text-primary; font-size: 30rpx; font-weight: 650; }
.filter-panel__loading { color: $color-primary; font-size: 22rpx; }
.filter-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22rpx 20rpx; }
.filter-field { min-width: 0; }
.filter-field__label { display: block; margin-bottom: 8rpx; color: $color-text-muted; font-size: 23rpx; }
.filter-picker { display: flex; min-height: 76rpx; padding: 0 20rpx; align-items: center; justify-content: space-between; color: $color-text-primary; background: $color-surface-subtle; border: 1rpx solid $color-border; border-radius: $radius-control; font-size: 25rpx; }
.filter-picker text:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@media (min-width: 760px) { .filter-grid { column-gap: 28rpx; } }
</style>
