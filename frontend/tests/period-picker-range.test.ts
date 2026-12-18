import { describe, expect, it } from "vitest";

import picker from "@/components/base/PeriodPicker.vue?raw";

describe("账期选择器·按月双面板", () => {
  it("上下叠两个年份面板，各自独立翻年", () => {
    expect(picker).toMatch(/const rangePanelYears = ref<number\[\]>\(/);
    expect(picker).toMatch(/function shiftPanel\(index: number, step: number\)/);
    expect(picker).toMatch(/props\.range \? rangePanelYears\.value : \[draftYear\.value\]/);
    // 两个面板都带左右箭头，各自只改自己那一年
    expect(picker).toMatch(/`period-picker-panel-\$\{panelIndex\}-prev-1`/);
    expect(picker).toMatch(/`period-picker-panel-\$\{panelIndex\}-next-1`/);
    // 不许再退回「上面板必须是下一年」的强绑定
    expect(picker).not.toMatch(/draftYear\.value \+ 1/);
    expect(picker).not.toMatch(/maxPanelYear/);
  });

  it("月份格子有起 / 区间 / 止 / 单月四种状态", () => {
    expect(picker).toMatch(/function cellState\(year: number, month: number\): "start" \| "end" \| "range" \| "single" \| "plain"/);
    expect(picker).toMatch(/period-picker__cell--\$\{cellState\(panelYear, m\)\}/);
    expect(picker).toMatch(/period-picker__cell-cap--start[\s\S]{0,120}起/);
    expect(picker).toMatch(/period-picker__cell-cap--end[\s\S]{0,120}止/);
  });

  it("相邻格连成一条带，端点用圆角收口", () => {
    expect(picker).toMatch(/function cellConnectsRight\(year: number, month: number\): boolean/);
    expect(picker).toMatch(/period-picker__cell--join-right/);
    expect(picker).toMatch(/\.period-picker__cell--start \{ border-radius: 14rpx 0 0 14rpx; \}/);
    expect(picker).toMatch(/\.period-picker__cell--end \{ border-radius: 0 14rpx 14rpx 0; \}/);
  });

  it("点第一下是待定态：步骤条与提示说明还在等另一端", () => {
    expect(picker).toMatch(/pending = ref<\{ keep: PropertyFeeMonthAnchor; editing: "start" \| "end" \} \| null>\(null\)/);
    expect(picker).toMatch(/再点一个月作为另一端/);
    expect(picker).toMatch(/period-picker__step--on/);
  });

  it("点端点可以只改那一端，点其他格则重新开始", () => {
    expect(picker).toMatch(/const atStart = year === span\.year && month === span\.start/);
    expect(picker).toMatch(/pending\.value = \{ keep: endAnchor\(span\), editing: "start" \}/);
    expect(picker).toMatch(/pending\.value = \{ keep: startAnchor\(span\), editing: "end" \}/);
    expect(picker).toMatch(/draftSpan\.value = \{ year, start: month, end: month \}/);
  });

  it("确定时把起始年 / 月与结束年 / 月都发出去，跨年才不会丢", () => {
    expect(picker).toMatch(/emit\("update:year", draftSpan\.value\.year\)/);
    expect(picker).toMatch(/emit\("update:monthEndYear", propertyFeeSpanEndYear\(draftSpan\.value\)\)/);
  });

  it("单月模式（商铺费、商铺水电）仍然只发年 + 月", () => {
    expect(picker).toMatch(/emit\("update:year", draftYear\.value\)/);
    expect(picker).toMatch(/emit\("update:month", draftMonth\.value\)/);
    expect(picker).toMatch(/if \(!props\.range\) return formatPeriodSummary\(props\.year \?\? businessYear\.value, props\.month\)/);
  });
});
