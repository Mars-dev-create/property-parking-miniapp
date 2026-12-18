import { describe, expect, it } from "vitest";

import page from "@/pages/building-extra/room-utility/index.vue?raw";
import section from "@/components/utilities/RoomUtilitiesSection.vue?raw";

function functionBody(source: string, name: string): string {
  const start = source.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`missing ${name}`);
  const end = source.indexOf("\n}\n", start);
  return source.slice(start, end);
}

describe("水电费表号可编辑", () => {
  it("户号水电页不再单独放「修改表号」入口", () => {
    expect(page).not.toMatch(/修改表号/);
    expect(page).not.toMatch(/meter-edit/);
    expect(page).not.toMatch(/utility-section__meter--action/);
    expect(page).toMatch(/<text class="utility-section__meter">\{\{ section\.chip \}\}<\/text>/);
  });

  it("录入读数面板里的表号是可编辑输入，并带出当前表号", () => {
    expect(page).toMatch(
      /<input v-model="draft\.meterNumber" class="issue-card__input" :disabled="submitting" placeholder="请输入表号" \/>/,
    );
    const reset = functionBody(page, "resetDraft");
    expect(reset).toMatch(/draft\.meterNumber = meter\?\.meter_number \?\? ""/);
  });

  it("物业自用表不显示表号输入，避免触发后端必填校验", () => {
    expect(page).toMatch(/v-if="draft\.kind !== 'property'" class="issue-card__field">\s*<text class="issue-card__label">\{\{ section\.type === "water"/);
  });

  it("表号有改动就随出账一起保存，并带乐观锁版本", () => {
    const ensure = functionBody(page, "ensureMeter");
    expect(ensure).toMatch(/const numberChanged =\s*\n?\s*draft\.kind !== "property" && number !== \(existing\.meter_number \?\? ""\)\.trim\(\)/);
    expect(ensure).toMatch(/if \(!kindChanged && !numberChanged\) return existing/);
    expect(ensure).toMatch(/setUtilityMeterKind\(existing\.meter_id, \{/);
    expect(ensure).toMatch(/version: existing\.version/);
    expect(ensure).toMatch(/\.\.\.\(numberChanged \? \{ meter_number: number \} : \{\}\)/);
  });

  it("修改已有账单时同样保存表计改动", () => {
    const submit = functionBody(page, "submitIssue");
    const correctBranch = submit.slice(
      submit.indexOf('plan.mode === "correct"'),
      submit.indexOf("correctUtilityRecord("),
    );
    expect(correctBranch).toMatch(/const meter = await ensureMeter\(type\);/);
    expect(correctBranch).toMatch(/if \(!meter\) return;/);
  });

  it("房间与商铺水电区保留表计卡片上的修改入口", () => {
    expect(section).toMatch(/data-testid="edit-utility-meter"/);
    expect(section).toMatch(/@click="openEditMeter"/);
    expect(section).toMatch(/operationMode === 'meter-edit'/);
  });

  it("房间与商铺水电区保存表号同样带乐观锁版本", () => {
    const submit = functionBody(section, "submitMeterEdit");
    expect(submit).toMatch(/setUtilityMeterKind\(meter\.meter_id, \{/);
    expect(submit).toMatch(/version: meter\.version/);
    expect(submit).toMatch(
      /meterDraft\.meterKind === "property" \? \{\} : \{ meter_number: meterNumber \}/,
    );
  });
});
