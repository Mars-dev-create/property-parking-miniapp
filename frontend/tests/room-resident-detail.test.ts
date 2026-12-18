import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const root = resolve(__dirname, "..");
const sheet = readFileSync(
  resolve(root, "src/pages/building/components/RoomQuickSheet.vue"),
  "utf8",
);
const residentPage = readFileSync(
  resolve(root, "src/pages/building-extra/room-resident/index.vue"),
  "utf8",
);
const feePage = readFileSync(
  resolve(root, "src/pages/building-extra/room-fee/index.vue"),
  "utf8",
);
const utilityPage = readFileSync(
  resolve(root, "src/pages/building-extra/room-utility/index.vue"),
  "utf8",
);

describe("room resident detail workflow", () => {
  it("uses one resident detail route for owner, tenant, and living detail edits", () => {
    expect(sheet).toContain("/pages/building-extra/room-resident/index");
    expect(sheet).not.toContain("/pages/building-extra/room-owner/index");
    expect(sheet).not.toContain("/pages/building-extra/room-tenant/index");
    expect(sheet).not.toContain("户号设置");
    expect(sheet).toContain("住户信息未登记");
    expect(sheet).toContain("点击添加业主或租户");
    expect(sheet).not.toContain("data-testid=\"room-sheet-modern-settings\"");
  });

  it("uses communication record wording and keeps remark after resident fields", () => {
    expect(residentPage).toContain("沟通记录");
    expect(residentPage).toContain("本页面收集的个人信息仅用于物业服务联系");
    expect(residentPage).toContain("物业用房");
    expect(residentPage).toContain("企业使用");
    expect(residentPage).toContain("保存本条记录");
    expect(residentPage).not.toContain("业主原声");
    expect(residentPage.indexOf("备注")).toBeGreaterThan(residentPage.indexOf("沟通记录"));
  });

  it("offers a utility meter management entry when no meter is active", () => {
    expect(sheet).toContain("水电费未登记");
    expect(sheet).toContain("点击登记水表或电表");
    expect(sheet).toContain("/pages/building-extra/room-utility/index");
    expect(utilityPage).toContain("新增电表");
    expect(utilityPage).toContain("新增水表");
  });

  it("keeps unregistered utility issue actions disabled and uses bottom sheets for billing", () => {
    expect(utilityPage).not.toContain("utility-section__issue");
    expect(utilityPage).toContain("utility-section__head-action");
    expect(utilityPage).toContain("新增电表");
    expect(utilityPage).toContain("新增水表");
    expect(utilityPage).toContain("utility-sheet-backdrop");
    expect(utilityPage).toContain("utility-sheet__grabber");
    expect(utilityPage).toContain("issue-card__readonly");
    expect(utilityPage).toContain("issue-card__chevron");
    expect(utilityPage).toContain("color: #554b46");
    expect(utilityPage).toContain("panel === 'meter'");
    expect(utilityPage).toContain("submitMeter(section.type)");
    expect(utilityPage).toContain("本期用量");
  });

  it("keeps utility sheet taps inside the sheet and removes redundant helper copy and issue entry", () => {
    expect(utilityPage).toContain('@tap="closePanel"');
    expect(utilityPage).toContain('@tap.stop');
    expect(utilityPage).not.toContain("水电账单与物业费统一在");
    expect(utilityPage).not.toContain("先登记表号和初始读数");
    expect(utilityPage).not.toContain("utility-section__issue");
    expect(utilityPage).toContain("水电费");
    expect(sheet).toContain('data-testid="room-sheet-fee-row"');
    expect(sheet).toContain("上一周期");
  });

  it("keeps the property fee first screen focused on billing actions", () => {
    expect(feePage).not.toContain("复制催缴话术");
    expect(feePage).not.toContain("复制紧急话术");
    expect(feePage).toContain("登记缴费");
    expect(feePage).toContain("缴费流水");
  });

  it("uses validated subject-specific payloads before saving", () => {
    expect(residentPage).toContain("buildUpdateSubjectInput(");
    expect(residentPage).toContain("validateSubjectDraft(");
    expect(residentPage).not.toContain('organization_name: person.subjectType === "organization" ? name : null');
  });

  it("converts canonical +86 contacts before showing or validating editable resident phones", () => {
    expect(residentPage).toContain("formatPhoneForDisplay(");
    expect(residentPage).toContain('subject.contacts.find((item) => item.contact_type === "phone")?.full_value');
    expect(residentPage).toContain("const displayPhone = formatPhoneForDisplay(person.phone);");
    expect(residentPage).toContain("if (displayPhone !== person.phone) person.phone = displayPhone;");
  });
});
