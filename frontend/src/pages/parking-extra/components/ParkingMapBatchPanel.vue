<script setup lang="ts">
import { ref } from "vue";

export interface ParkingMapRowForm {
  count: number;
  width: number;
  length: number;
  gap: number;
  rotation: number;
}

export interface ParkingMapArrayForm {
  rows: number;
  columns: number;
  columnStep: number;
  rowStep: number;
}

export interface ParkingMapDoubleRowForm extends ParkingMapRowForm {
  aisleWidth: number;
  facing: "same" | "opposite";
}

export interface ParkingMapPathForm {
  count: number;
  width: number;
  length: number;
  gap: number;
  lateralOffset: number;
}

export interface ParkingMapAppendRowForm {
  count: number;
  gap: number;
}

const props = defineProps<{
  hasStart: boolean;
  startLabel: string;
  unboundCount: number;
  selectedCount: number;
  selectedParkingCount: number;
  selectedRowCount: number;
  roadSelected: boolean;
}>();

const emit = defineEmits<{
  row: [form: ParkingMapRowForm];
  doubleRow: [form: ParkingMapDoubleRowForm];
  array: [form: ParkingMapArrayForm];
  mirror: [axis: "horizontal" | "vertical"];
  alongRoad: [form: ParkingMapPathForm];
  previewBinding: [];
  appendRow: [form: ParkingMapAppendRowForm];
  splitRow: [splitAt: number];
}>();

const section = ref<"row" | "selection" | "road">("row");
const count = ref(10);
const parkingWidth = ref(2.5);
const parkingLength = ref(5);
const gap = ref(0.5);
const rotation = ref(0);
const aisleWidth = ref(4);
const facing = ref<"same" | "opposite">("opposite");
const arrayRows = ref(2);
const arrayColumns = ref(2);
const columnStep = ref(3);
const rowStep = ref(6);
const lateralOffset = ref(3);
const splitAt = ref(1);

function rowForm(): ParkingMapRowForm {
  return {
    count: count.value,
    width: parkingWidth.value,
    length: parkingLength.value,
    gap: gap.value,
    rotation: rotation.value,
  };
}

function emitDoubleRow(): void {
  emit("doubleRow", {
    ...rowForm(),
    aisleWidth: aisleWidth.value,
    facing: facing.value,
  });
}

function emitArray(): void {
  emit("array", {
    rows: arrayRows.value,
    columns: arrayColumns.value,
    columnStep: columnStep.value,
    rowStep: rowStep.value,
  });
}

function emitAlongRoad(): void {
  emit("alongRoad", {
    count: count.value,
    width: parkingWidth.value,
    length: parkingLength.value,
    gap: gap.value,
    lateralOffset: lateralOffset.value,
  });
}
</script>

<template>
  <view class="batch-panel">
    <view class="panel-heading">
      <view>
        <text class="panel-title">批量布局</text>
        <text class="panel-subtitle">一次生成，一次撤销</text>
      </view>
      <view class="mode-segment">
        <button :class="{ active: section === 'row' }" @click="section = 'row'">车位排</button>
        <button :class="{ active: section === 'selection' }" @click="section = 'selection'">选中项</button>
        <button :class="{ active: section === 'road' }" @click="section = 'road'">沿道路</button>
      </view>
    </view>

    <template v-if="section === 'row'">
      <view class="form-grid">
        <label><text>数量</text><input v-model.number="count" type="number" /></label>
        <label><text>宽度(m)</text><input v-model.number="parkingWidth" type="digit" /></label>
        <label><text>长度(m)</text><input v-model.number="parkingLength" type="digit" /></label>
        <label><text>间距(m)</text><input v-model.number="gap" type="digit" /></label>
        <label><text>旋转角</text><input v-model.number="rotation" type="number" /></label>
        <label><text>车道宽(m)</text><input v-model.number="aisleWidth" type="digit" /></label>
      </view>
      <view class="option-row">
        <text>第二排方向</text>
        <view class="mini-segment">
          <button :class="{ active: facing === 'opposite' }" @click="facing = 'opposite'">相向</button>
          <button :class="{ active: facing === 'same' }" @click="facing = 'same'">同向</button>
        </view>
      </view>
      <text class="status-line">{{ startLabel }} · 可绑定 {{ unboundCount }} 个业务车位</text>
      <view class="action-row">
        <button class="primary-action" :disabled="!hasStart" @click="emit('row', rowForm())">生成一排</button>
        <button class="secondary-action" :disabled="!hasStart" @click="emitDoubleRow">生成双排</button>
      </view>
    </template>

    <template v-else-if="section === 'selection'">
      <view class="form-grid">
        <label><text>行数</text><input v-model.number="arrayRows" type="number" /></label>
        <label><text>列数</text><input v-model.number="arrayColumns" type="number" /></label>
        <label><text>列步距(m)</text><input v-model.number="columnStep" type="digit" /></label>
        <label><text>行步距(m)</text><input v-model.number="rowStep" type="digit" /></label>
        <label><text>追加数量</text><input v-model.number="count" type="number" /></label>
        <label><text>追加间距(m)</text><input v-model.number="gap" type="digit" /></label>
        <label><text>拆分位置</text><input v-model.number="splitAt" type="number" /></label>
      </view>
      <text class="status-line">当前选中 {{ selectedCount }} 个图元，其中车位 {{ selectedParkingCount }} 个</text>
      <view class="action-row action-row--wrap">
        <button class="primary-action" :disabled="selectedCount === 0" @click="emitArray">阵列复制</button>
        <button class="secondary-action" :disabled="selectedCount === 0" @click="emit('mirror', 'vertical')">左右镜像</button>
        <button class="secondary-action" :disabled="selectedCount === 0" @click="emit('mirror', 'horizontal')">上下镜像</button>
        <button class="secondary-action" :disabled="selectedParkingCount === 0" @click="emit('previewBinding')">绑定预览</button>
        <button class="secondary-action" :disabled="selectedRowCount === 0 || unboundCount === 0" @click="emit('appendRow', { count, gap })">行末追加</button>
        <button class="secondary-action" :disabled="selectedRowCount < 2" @click="emit('splitRow', splitAt)">拆分车位排</button>
      </view>
    </template>

    <template v-else>
      <view class="form-grid">
        <label><text>数量</text><input v-model.number="count" type="number" /></label>
        <label><text>横向偏移(m)</text><input v-model.number="lateralOffset" type="digit" /></label>
        <label><text>宽度(m)</text><input v-model.number="parkingWidth" type="digit" /></label>
        <label><text>长度(m)</text><input v-model.number="parkingLength" type="digit" /></label>
        <label><text>间距(m)</text><input v-model.number="gap" type="digit" /></label>
      </view>
      <text class="status-line">{{ roadSelected ? '已选中道路，可按折线累计距离排列' : '请先在画布中选中一条道路' }}</text>
      <button class="primary-action primary-action--full" :disabled="!roadSelected" @click="emitAlongRoad">沿道路生成</button>
    </template>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.batch-panel {
  margin-top: 14rpx;
  padding: 18rpx;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: $radius-card;
}

.panel-heading,
.mode-segment,
.mini-segment,
.option-row,
.action-row {
  display: flex;
  align-items: center;
}

.panel-heading,
.option-row {
  justify-content: space-between;
  gap: 12rpx;
}

.panel-title,
.panel-subtitle,
.status-line {
  display: block;
}

.panel-title { font-size: 25rpx; font-weight: 750; }
.panel-subtitle { margin-top: 4rpx; color: $color-text-tertiary; font-size: 18rpx; }

.mode-segment,
.mini-segment {
  padding: 4rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.mode-segment button,
.mini-segment button {
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 12rpx;
  color: $color-text-secondary;
  font-size: 18rpx;
  line-height: $control-hit-min;
  background: transparent;
  border-radius: $radius-control;
}

.mode-segment button.active,
.mini-segment button.active {
  color: #ffffff;
  background: $color-primary;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12rpx;
  margin-top: 16rpx;
}

.form-grid label,
.option-row {
  min-height: 78rpx;
  padding: 8rpx 12rpx;
  color: $color-text-secondary;
  font-size: 20rpx;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.form-grid label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
}

.form-grid input {
  width: 112rpx;
  min-height: 54rpx;
  padding: 0 8rpx;
  text-align: right;
  background: $color-surface;
  border: 1rpx solid $color-border;
  border-radius: 8rpx;
}

.option-row { margin-top: 12rpx; }
.status-line { margin: 14rpx 0; color: $color-text-tertiary; font-size: 20rpx; }
.action-row { gap: 10rpx; }
.action-row--wrap { flex-wrap: wrap; }

.primary-action,
.secondary-action {
  flex: 1;
  min-height: $control-hit-min;
  margin: 0;
  padding: 0 14rpx;
  font-size: 20rpx;
  font-weight: 700;
  line-height: $control-hit-min;
  border-radius: $radius-control;
}

.primary-action { color: #ffffff; background: $color-primary; }
.secondary-action { color: $color-primary-text; background: $color-primary-soft; border: 1rpx solid $color-primary-border; }
.primary-action--full { width: 100%; }
.primary-action[disabled], .secondary-action[disabled] { opacity: .45; }
</style>
