<script setup lang="ts">
import { computed, ref } from "vue";

import {
  propertyFeeActiveShortcut,
  propertyFeeApplyMonth,
  propertyFeeShortcutSpan,
  propertyFeeSpanEndYear,
  propertyFeeSpanIndexRange,
  propertyFeeSpanLabel,
  type PropertyFeeMonthAnchor,
  type PropertyFeeMonthSpan,
  type PropertyFeeShortcut,
} from "@/pages/building/model";
import { useScopeStore } from "@/stores/scope";

const props = withDefaults(
  defineProps<{
    /** 起始年。range 模式下结束年可以是它的下一年。 */
    year?: number;
    /** 起始月；"all" 表示整年。 */
    month?: number | "all";
    monthEnd?: number;
    monthEndYear?: number;
    range?: boolean;
    minYear?: number;
    maxYear?: number;
    title?: string;
  }>(),
  {
    month: "all",
    range: false,
    title: "选择账期",
  },
);

const emit = defineEmits<{
  "update:year": [value: number];
  "update:month": [value: number | "all"];
  "update:monthEnd": [value: number];
  "update:monthEndYear": [value: number];
  confirm: [];
}>();

const scopeStore = useScopeStore();

const now = new Date();
const currentMonth = now.getMonth() + 1;
const quarterStartMonth = Math.floor((currentMonth - 1) / 3) * 3 + 1;
const months = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

const businessYear = computed(() => {
  const stored = scopeStore.businessYear;
  return stored && stored >= 2000 ? stored : now.getFullYear();
});

const minYear = computed(() => props.minYear ?? businessYear.value - 5);
const maxYear = computed(() => props.maxYear ?? businessYear.value + 1);

/** range 模式下上下两个年份面板各自独立，上面看 2024、下面看 2026 是允许的。 */
const rangePanelYears = ref<number[]>([businessYear.value, businessYear.value + 1]);

function clampYear(year: number): number {
  return Math.min(Math.max(year, minYear.value), maxYear.value);
}

function setPanelYears(startYear: number, endYear: number) {
  const top = clampYear(startYear);
  rangePanelYears.value = [top, clampYear(Math.max(top + 1, endYear))];
}

function shiftPanel(index: number, step: number) {
  if (!props.range) {
    draftYear.value = clampYear(draftYear.value + step);
    return;
  }
  const next = [...rangePanelYears.value];
  next[index] = clampYear((next[index] ?? minYear.value) + step);
  rangePanelYears.value = next;
}

const quickOptions: ReadonlyArray<{ key: PropertyFeeShortcut; label: string }> = [
  { key: "all", label: "整年" },
  { key: "h1", label: "上半年" },
  { key: "h2", label: "下半年" },
  { key: "quarter", label: "本季度" },
  // 它实际取的是「本年 1 月至本月」（不跨年），别再叫「近 12 个月」误导催缴
  { key: "recent12", label: "今年以来" },
];

const open = ref(false);
const draftYear = ref(businessYear.value);
const draftMonth = ref<number | "all">("all");
const draftSpan = ref<PropertyFeeMonthSpan>({ year: businessYear.value, start: 1, end: 12 });
/** 待定的另一端：keep 是保留的那一头，editing 说明这次在选哪一头。 */
const pending = ref<{ keep: PropertyFeeMonthAnchor; editing: "start" | "end" } | null>(null);

const panelYears = computed(() =>
  props.range ? rangePanelYears.value : [draftYear.value],
);

function startAnchor(span: PropertyFeeMonthSpan): PropertyFeeMonthAnchor {
  return { year: span.year, month: span.start };
}

function endAnchor(span: PropertyFeeMonthSpan): PropertyFeeMonthAnchor {
  return { year: propertyFeeSpanEndYear(span), month: span.end };
}

function syncDrafts() {
  const year = props.year ?? businessYear.value;
  draftYear.value = clampYear(year);
  draftMonth.value = props.month;
  if (!props.range) return;
  if (props.month === "all") {
    draftSpan.value = { year, start: 1, end: 12 };
  } else {
    const end = props.monthEnd ?? props.month;
    const endYear = props.monthEndYear ?? year;
    const parts = propertyFeeApplyMonth(
      { year, start: props.month, end: props.month },
      { year, month: props.month },
      { year: endYear, month: end },
    );
    draftSpan.value = parts.span;
  }
  setPanelYears(draftSpan.value.year, propertyFeeSpanEndYear(draftSpan.value));
  pending.value = null;
}

function openPanel() {
  syncDrafts();
  open.value = true;
}

function closePanel() {
  open.value = false;
}

function pickQuick(key: PropertyFeeShortcut) {
  if (!props.range) {
    if (key === "all") draftMonth.value = "all";
    else if (key === "h1") draftMonth.value = 1;
    else if (key === "h2") draftMonth.value = 7;
    else if (key === "quarter") draftMonth.value = quarterStartMonth;
    else draftMonth.value = currentMonth;
    return;
  }
  const span = propertyFeeShortcutSpan(key, draftYear.value, now);
  draftSpan.value = span;
  draftYear.value = clampYear(span.year);
  setPanelYears(span.year, propertyFeeSpanEndYear(span));
  pending.value = null;
}

function pickCell(year: number, month: number) {
  if (!props.range) {
    draftYear.value = year;
    draftMonth.value = month;
    return;
  }
  const span = draftSpan.value;
  if (pending.value) {
    draftSpan.value = propertyFeeApplyMonth(span, pending.value.keep, { year, month }).span;
    pending.value = null;
    return;
  }
  const atStart = year === span.year && month === span.start;
  const atEnd = year === propertyFeeSpanEndYear(span) && month === span.end;
  if (atStart && atEnd) {
    pending.value = { keep: { year, month }, editing: "end" };
    return;
  }
  if (atStart) {
    pending.value = { keep: endAnchor(span), editing: "start" };
    return;
  }
  if (atEnd) {
    pending.value = { keep: startAnchor(span), editing: "end" };
    return;
  }
  draftSpan.value = { year, start: month, end: month };
  pending.value = { keep: { year, month }, editing: "end" };
}

function cellState(year: number, month: number): "start" | "end" | "range" | "single" | "plain" {
  if (!props.range) return draftMonth.value === month && draftYear.value === year ? "single" : "plain";
  const span = draftSpan.value;
  const index = year * 12 + (month - 1);
  const { from, to } = propertyFeeSpanIndexRange(span);
  if (from === to) return index === from ? "single" : "plain";
  if (index === from) return "start";
  if (index === to) return "end";
  return index > from && index < to ? "range" : "plain";
}

/** 该格是否在区间里且右侧还有区间内容——用于把相邻格连成一条带。 */
function cellConnectsRight(year: number, month: number): boolean {
  if (!props.range) return false;
  const index = year * 12 + (month - 1);
  const { from, to } = propertyFeeSpanIndexRange(draftSpan.value);
  return index >= from && index < to;
}

function clearSelection() {
  if (props.range) {
    draftSpan.value = { year: businessYear.value, start: 1, end: 12 };
    draftYear.value = clampYear(businessYear.value);
    setPanelYears(businessYear.value, businessYear.value + 1);
  } else {
    draftYear.value = clampYear(businessYear.value);
    draftMonth.value = "all";
  }
  pending.value = null;
}

function confirm() {
  if (props.range) {
    emit("update:year", draftSpan.value.year);
    emit("update:month", draftSpan.value.start);
    emit("update:monthEnd", draftSpan.value.end);
    emit("update:monthEndYear", propertyFeeSpanEndYear(draftSpan.value));
  } else {
    emit("update:year", draftYear.value);
    emit("update:month", draftMonth.value);
  }
  open.value = false;
  emit("confirm");
}

const activeQuick = computed<PropertyFeeShortcut | null>(() => {
  if (props.range) return propertyFeeActiveShortcut(draftSpan.value, now);
  if (draftMonth.value === "all") return "all";
  if (draftMonth.value === 1) return "h1";
  if (draftMonth.value === 7) return "h2";
  if (draftMonth.value === quarterStartMonth) return "quarter";
  if (draftMonth.value === currentMonth) return "recent12";
  return null;
});

function formatPeriodSummary(year: number, month: number | "all"): string {
  return `${year} 年 · ${month === "all" ? "整年" : `${month} 月`}`;
}

const selectionSummary = computed(() =>
  props.range
    ? propertyFeeSpanLabel(draftSpan.value)
    : formatPeriodSummary(draftYear.value, draftMonth.value),
);

const entrySummary = computed(() => {
  if (!props.range) return formatPeriodSummary(props.year ?? businessYear.value, props.month);
  const year = props.year ?? businessYear.value;
  if (props.month === "all") return propertyFeeSpanLabel({ year, start: 1, end: 12 });
  const startMonth = props.month;
  const endMonth = props.monthEnd ?? props.month;
  const endYear = props.monthEndYear ?? year;
  return propertyFeeSpanLabel(
    propertyFeeApplyMonth(
      { year, start: startMonth, end: startMonth },
      { year, month: startMonth },
      { year: endYear, month: endMonth },
    ).span,
  );
});

const startLabel = computed(() => {
  const span = draftSpan.value;
  return `${span.year} 年 ${span.start} 月`;
});
const endLabel = computed(() => {
  const span = draftSpan.value;
  return `${propertyFeeSpanEndYear(span)} 年 ${span.end} 月`;
});
const pendingText = computed(() => {
  if (!pending.value) return "";
  const keep = pending.value.keep;
  const label = `${keep.year} 年 ${keep.month} 月`;
  return pending.value.editing === "end"
    ? `起点 ${label} · 再点一个月作为另一端`
    : `终点 ${label} · 再点一个月作为另一端`;
});

const footerSummary = computed(() =>
  props.range && pending.value ? pendingText.value : `已选：${selectionSummary.value}`,
);
</script>

<template>
  <view class="period-picker">
    <view
      class="period-picker__entry"
      role="button"
      data-testid="period-picker"
      @click="openPanel"
    >
      <text class="period-picker__entry-label">账期</text>
      <text class="period-picker__entry-sep">·</text>
      <text class="period-picker__entry-summary" data-testid="period-picker-summary">{{ entrySummary }}</text>
      <text class="period-picker__entry-caret">▾</text>
    </view>

    <view v-if="open" class="period-picker__mask" @click="closePanel">
      <view class="period-picker__sheet" data-testid="period-picker-sheet" @click.stop>
        <view class="period-picker__bar" />
        <view class="period-picker__hd">
          <text class="period-picker__title">{{ title }}</text>
          <text
            class="period-picker__close"
            role="button"
            data-testid="period-picker-close"
            @click="closePanel"
          >
            关闭
          </text>
        </view>

        <view class="period-picker__quicks">
          <view
            v-for="option in quickOptions"
            :key="option.key"
            class="period-picker__quick-chip"
            :class="{ 'period-picker__quick-chip--active': activeQuick === option.key }"
            role="button"
            data-testid="period-picker-quick"
            @click="pickQuick(option.key)"
          >
            <text class="period-picker__quick-text">{{ option.label }}</text>
          </view>
        </view>

        <view v-if="range" class="period-picker__steps">
          <view
            class="period-picker__step"
            :class="{
              'period-picker__step--on': pending ? pending.editing === 'start' : false,
              'period-picker__step--done': !pending,
            }"
          >
            <text class="period-picker__step-no">1</text>
            <text class="period-picker__step-text">起始 {{ startLabel }}</text>
          </view>
          <view class="period-picker__step-link" />
          <view
            class="period-picker__step"
            :class="{
              'period-picker__step--on': pending ? pending.editing === 'end' : false,
              'period-picker__step--done': !pending,
            }"
          >
            <text class="period-picker__step-no">2</text>
            <text class="period-picker__step-text">结束 {{ endLabel }}</text>
          </view>
        </view>

        <text v-if="range && pending" class="period-picker__hint">{{ pendingText }}</text>

        <view class="period-picker__panels">
          <view v-for="(panelYear, panelIndex) in panelYears" :key="panelIndex" class="period-picker__panel">
            <view class="period-picker__panel-hd">
              <view class="period-picker__panel-nav">
                <text
                  class="period-picker__panel-arrow"
                  role="button"
                  :data-testid="`period-picker-panel-${panelIndex}-prev-5`"
                  @click="shiftPanel(panelIndex, -5)"
                >«</text>
                <text
                  class="period-picker__panel-arrow"
                  role="button"
                  :data-testid="`period-picker-panel-${panelIndex}-prev-1`"
                  @click="shiftPanel(panelIndex, -1)"
                >‹</text>
              </view>
              <text class="period-picker__panel-title">{{ panelYear }}年</text>
              <view class="period-picker__panel-nav">
                <text
                  class="period-picker__panel-arrow"
                  role="button"
                  :data-testid="`period-picker-panel-${panelIndex}-next-1`"
                  @click="shiftPanel(panelIndex, 1)"
                >›</text>
                <text
                  class="period-picker__panel-arrow"
                  role="button"
                  :data-testid="`period-picker-panel-${panelIndex}-next-5`"
                  @click="shiftPanel(panelIndex, 5)"
                >»</text>
              </view>
            </view>
            <view class="period-picker__cells">
              <view
                v-for="m in months"
                :key="m"
                class="period-picker__cell"
                :class="[
                  `period-picker__cell--${cellState(panelYear, m)}`,
                  { 'period-picker__cell--join-right': cellConnectsRight(panelYear, m) },
                ]"
                role="button"
                data-testid="period-picker-month"
                :data-month="m"
                :data-year="panelYear"
                @click="pickCell(panelYear, m)"
              >
                <text
                  v-if="cellState(panelYear, m) === 'start'"
                  class="period-picker__cell-cap period-picker__cell-cap--start"
                >起</text>
                <text
                  v-if="cellState(panelYear, m) === 'end'"
                  class="period-picker__cell-cap period-picker__cell-cap--end"
                >止</text>
                <text class="period-picker__cell-label">{{ m }} 月</text>
              </view>
            </view>
          </view>
        </view>

        <view class="period-picker__selrow">
          <text class="period-picker__sel-summary" data-testid="period-picker-selection">{{ footerSummary }}</text>
          <text
            class="period-picker__clear"
            role="button"
            data-testid="period-picker-clear"
            @click="clearSelection"
          >
            清空
          </text>
        </view>
        <view class="period-picker__buttons">
          <button
            class="period-picker__button period-picker__button--cancel"
            data-testid="period-picker-cancel"
            @click="closePanel"
          >
            取消
          </button>
          <button
            class="period-picker__button period-picker__button--confirm"
            data-testid="period-picker-confirm"
            @click="confirm"
          >
            确定
          </button>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.period-picker__entry {
  display: flex;
  align-items: center;
  gap: 8rpx;
  height: 88rpx;
  padding: 0 28rpx;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 18rpx;
}
.period-picker__entry-label { color: $color-text-muted; font-size: 24rpx; }
.period-picker__entry-sep { color: $color-text-muted; font-size: 24rpx; }
.period-picker__entry-summary { flex: 1 1 auto; min-width: 0; color: $color-text-primary; font-size: 26rpx; font-weight: 700; }
.period-picker__entry-caret { color: $color-text-muted; font-size: 22rpx; }

.period-picker__mask {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgba(28, 16, 12, 0.45);
}
.period-picker__sheet {
  width: 100%;
  max-height: 88vh;
  padding-bottom: env(safe-area-inset-bottom);
  background: $color-surface;
  border-radius: 32rpx 32rpx 0 0;
  overflow: hidden;
}
.period-picker__bar { width: 96rpx; height: 8rpx; margin: 16rpx auto 8rpx; background: $color-border; border-radius: 999rpx; }
.period-picker__hd { display: flex; align-items: center; justify-content: space-between; padding: 8rpx 36rpx 16rpx; }
.period-picker__title { color: $color-text-primary; font-size: 32rpx; font-weight: 800; }
.period-picker__close { color: $color-text-muted; font-size: 26rpx; }

.period-picker__quicks { display: flex; flex-wrap: wrap; gap: 12rpx; padding: 0 36rpx 16rpx; }
.period-picker__quick-chip {
  display: flex;
  align-items: center;
  height: 60rpx;
  padding: 0 24rpx;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: 999rpx;
}
.period-picker__quick-chip--active { background: $color-primary-soft; border-color: $color-primary; }
.period-picker__quick-text { color: $color-text-secondary; font-size: 24rpx; }
.period-picker__quick-chip--active .period-picker__quick-text { color: $color-primary-text; font-weight: 700; }

.period-picker__steps { display: flex; align-items: center; gap: 12rpx; padding: 0 36rpx 12rpx; }
.period-picker__step {
  display: flex;
  align-items: center;
  gap: 8rpx;
  height: 52rpx;
  padding: 0 20rpx;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: 999rpx;
}
.period-picker__step--on { background: $color-primary-soft; border-color: $color-primary; }
.period-picker__step--done { background: $color-primary-soft; border-color: $color-primary-soft; }
.period-picker__step-no {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28rpx;
  height: 28rpx;
  color: #fff;
  font-size: 18rpx;
  background: $color-text-faint;
  border-radius: 999rpx;
}
.period-picker__step--on .period-picker__step-no,
.period-picker__step--done .period-picker__step-no { background: $color-primary; }
.period-picker__step-text { color: $color-text-secondary; font-size: 22rpx; }
.period-picker__step--on .period-picker__step-text { color: $color-primary-text; font-weight: 700; }
.period-picker__step--done .period-picker__step-text { color: $color-primary-text; }
.period-picker__step-link { flex: 0 0 24rpx; height: 2rpx; background: $color-border; }

.period-picker__hint {
  display: block;
  margin: 0 36rpx 12rpx;
  padding: 12rpx 20rpx;
  color: $color-primary-text;
  font-size: 22rpx;
  background: $color-primary-soft;
  border-radius: 16rpx;
}

.period-picker__panels { padding: 0 36rpx; }
.period-picker__panel { padding: 16rpx 0 20rpx; }
.period-picker__panel + .period-picker__panel { border-top: 2rpx solid $color-border-subtle; }
.period-picker__panel-hd { display: flex; align-items: center; justify-content: center; gap: 24rpx; margin-bottom: 12rpx; }
.period-picker__panel-title { color: $color-text-primary; font-size: 28rpx; font-weight: 800; }
.period-picker__panel-nav { display: flex; gap: 20rpx; }
.period-picker__panel-arrow { color: $color-text-muted; font-size: 26rpx; padding: 4rpx 8rpx; }

.period-picker__cells { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0; }
.period-picker__cell {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 76rpx;
  margin: 6rpx 0;
}
.period-picker__cell-label { color: $color-text-secondary; font-size: 24rpx; font-weight: 700; }
.period-picker__cell--plain { background: $color-surface; }
.period-picker__cell--single,
.period-picker__cell--start,
.period-picker__cell--end { background: $color-primary; }
.period-picker__cell--single { border-radius: 14rpx; }
.period-picker__cell--start { border-radius: 14rpx 0 0 14rpx; }
.period-picker__cell--end { border-radius: 0 14rpx 14rpx 0; }
.period-picker__cell--start.period-picker__cell--join-right { border-radius: 14rpx 0 0 14rpx; }
.period-picker__cell--range { background: $color-primary-soft; }
.period-picker__cell--join-right.period-picker__cell--range { border-radius: 0; }
.period-picker__cell--single .period-picker__cell-label,
.period-picker__cell--start .period-picker__cell-label,
.period-picker__cell--end .period-picker__cell-label { color: #fff; }
.period-picker__cell--range .period-picker__cell-label { color: $color-primary-text; }
.period-picker__cell-cap {
  position: absolute;
  top: 0;
  left: 8rpx;
  padding: 0 8rpx;
  height: 26rpx;
  color: $color-primary-text;
  font-size: 18rpx;
  line-height: 26rpx;
  background: rgba(255, 255, 255, 0.92);
  border-radius: 0 0 8rpx 8rpx;
}

.period-picker__selrow { display: flex; align-items: center; padding: 20rpx 36rpx 0; }
.period-picker__sel-summary { flex: 1 1 auto; min-width: 0; color: $color-text-secondary; font-size: 24rpx; }
.period-picker__clear { color: $color-primary-text; font-size: 24rpx; }
.period-picker__buttons { display: flex; gap: 20rpx; padding: 20rpx 36rpx 24rpx; }
.period-picker__button {
  flex: 1 1 0;
  height: 88rpx;
  color: $color-text-primary;
  font-size: 28rpx;
  font-weight: 700;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: 18rpx;
}
.period-picker__button--confirm { color: #fff; background: $color-primary; border-color: $color-primary; }
</style>
