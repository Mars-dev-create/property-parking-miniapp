import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (relative: string) => readFileSync(`${ROOT}${relative}`, "utf8");

describe("跨年欠费合并缴纳前端接入", () => {
  const service = read("src/services/billing.ts");
  const page = read("src/pages/building-extra/room-fee/index.vue");

  it("service 暴露 settleRoomArrears 并指向正确路径", () => {
    expect(service).toContain("export async function settleRoomArrears");
    expect(service).toContain("/rooms/${roomId}/actions/settle-arrears");
    expect(service).toContain("SettleRoomArrearsInput");
    expect(service).toContain("SettleRoomArrearsData");
  });

  it("请求体字段与后端契约一致", () => {
    // 后端要求 method + paid_at 必填，amount/proof_files/note 可选
    const start = service.indexOf("export type SettleRoomArrearsInput");
    const body = service.slice(start, service.indexOf("};", start));
    expect(body).toContain("method: PaymentMethod");
    expect(body).toContain("paid_at: string");
    expect(body).toMatch(/amount\?: string/);
    expect(body).toMatch(/proof_files\?: string\[\]/);
  });

  it("页面有结清入口，且只在存在欠费时显示", () => {
    expect(page).toContain('data-testid="room-fee-settle-all"');
    expect(page).toContain("outstandingBillCount > 0");
    expect(page).toContain("一次性结清全部欠费");
  });

  it("页面计算全部欠费，而不是只算当前账期", () => {
    // 合并缴纳要跨年，必须遍历 bills 汇总，不能只用 period.outstandingText
    expect(page).toContain("totalOutstandingCents");
    expect(page).toMatch(/bills\.value[\s\S]{0,200}outstanding_amount/);
  });

  it("结清成功后按返回明细就地更新本地账单", () => {
    expect(page).toContain("settleRoomArrears(");
    expect(page).toContain("data.lines");
    expect(page).toContain("bills.value.splice(index, 1");
  });

  it("结清金额超过全部欠费时前端先拦住", () => {
    expect(page).toContain("结清金额不能超过全部欠费");
  });

  it("结清前必须二次确认", () => {
    const start = page.indexOf("async function settleAllArrears");
    const body = page.slice(start, page.indexOf("async function", start + 10));
    expect(body).toContain("uni.showModal");
    expect(body).toContain("确认结清");
  });
});

describe("沟通记录回归", () => {
  const page = read("src/pages/building-extra/room-resident/index.vue");

  it("预览模式写入 communicationLogs（模板渲染的数据源）", () => {
    const start = page.indexOf("async function saveCommunicationRecord");
    const body = page.slice(start, page.indexOf("async function removeCommunicationRecord", start));
    const previewBlock = body.slice(
      body.indexOf("if (previewMode.value)"),
      body.indexOf("if (!room.value)"),
    );
    expect(previewBlock).toContain("communicationLogs.value = [");
  });

  it("底部保存不再提交 owner_voice", () => {
    const submitStart = page.indexOf("if (!previewMode.value) {");
    const submitEnd = page.indexOf("}", page.indexOf("resident_count: residentCountValue", submitStart));
    expect(page.slice(submitStart, submitEnd)).not.toContain("owner_voice:");
  });
});

describe("年度生成冲突策略", () => {
  const page = read("src/pages/building-extra/room-fee/index.vue");

  it("openCreate 复位 conflictPolicy，避免策略跨操作泄漏", () => {
    const start = page.indexOf("function openCreate(");
    const body = page.slice(start, page.indexOf("function openCreateWholeYear", start));
    expect(body).toContain('conflictPolicy.value = "abort"');
  });

  it("三处生成请求都带上 conflict_policy", () => {
    const matches = page.match(/conflict_policy: conflictPolicy\.value/g) ?? [];
    expect(matches.length).toBe(3);
  });

  it("跳过与覆盖都有独立入口", () => {
    expect(page).toContain("submitWithPolicy('skip')");
    expect(page).toContain("submitWithPolicy('overwrite')");
    expect(page).toContain("确认覆盖已有账单");
  });
});
