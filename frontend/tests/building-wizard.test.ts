import { beforeEach, describe, expect, it, vi } from "vitest";
import { createPinia, setActivePinia } from "pinia";
import { effectScope, nextTick } from "vue";
import { useBuildingWizard } from "@/pages/building/useBuildingWizard";
import { createDefaultBuildingDraft } from "@/pages/building/model";
import { savedBuildingRules, validateBuildingStep } from "@/pages/building/wizard-model";
import { useScopeStore } from "@/stores/scope";
import { createBuilding, getBuilding, previewBuilding, updateBuilding, type BuildingDetail } from "@/services/buildings";
import { ApiClientError } from "@/api/response";

const hooks = vi.hoisted(() => ({ load: (_options: Record<string, string>) => {} }));
vi.mock("@dcloudio/uni-app", () => ({ onLoad: (callback: typeof hooks.load) => { hooks.load = callback; }, onBackPress: vi.fn() }));
vi.mock("@/composables/useProtectedPage", () => ({ useProtectedPage: () => ({ ready: Promise.resolve(true) }) }));
vi.mock("@/services/buildings", () => ({ createBuilding: vi.fn(), getBuilding: vi.fn(), previewBuilding: vi.fn(), updateBuilding: vi.fn() }));

const detail: BuildingDetail = {
  building_id: "building-test", tenant_id: "tenant-test", community_id: "community-test", name: "虚构甲楼", status: "active", version: 7,
  unit_count: 1, floor_count: 2, room_count: 4,
  generation: { version: 2, mode: "explicit", start_floor: 1, highest_floor: 2, default_rooms_per_floor: 2, numbering_style: "floor_sequence", skipped_floors: [], excluded_room_numbers: ["102"], units: [{ unit_no: 1, name: "东单元", default_rooms_per_floor: 2 }], floor_overrides: [] },
  units: [{ unit_id: "unit-test", unit_no: 1, name: "东单元", status: "active", room_count: 4 }],
};
const prepared = { preview_fingerprint: "a".repeat(64), unit_count: 1, floor_count: 2, unit_floor_count: 2, room_count: 4, residential_room_count: 4, non_residential_space_count: 0, special_floor_count: 0, units: [], warnings: [] };

async function setup(editing = false) {
  const scope = effectScope();
  const wizard = scope.run(() => useBuildingWizard())!;
  hooks.load(editing ? { building_id: detail.building_id } : {});
  await vi.waitFor(() => expect(wizard.initializing.value).toBe(false));
  return { wizard, stop: () => scope.stop() };
}

async function fillAndSave(wizard: ReturnType<typeof useBuildingWizard>) {
  Object.assign(wizard.draft.value, { name: "虚构乙楼", startFloor: "1", highestFloor: "2", defaultRoomsPerFloor: "2" });
  await nextTick();
  await wizard.submit();
  await wizard.submit();
}

describe("楼栋单页创建", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    setActivePinia(createPinia());
    useScopeStore().setScope("tenant-test", "community-test", {
      communityName: "阳光小区",
      permissions: ["building.write"],
    });
    vi.stubGlobal("uni", { getStorageSync: vi.fn(), setStorageSync: vi.fn(), removeStorageSync: vi.fn(), pageScrollTo: vi.fn(), showToast: vi.fn(), setNavigationBarTitle: vi.fn(), switchTab: vi.fn(), showModal: vi.fn(async (options?: { title?: string }) => ({ confirm: options?.title !== "放弃未保存的修改？" })) });
    vi.mocked(getBuilding).mockResolvedValue(structuredClone(detail));
    vi.mocked(previewBuilding).mockResolvedValue(prepared);
    vi.mocked(createBuilding).mockResolvedValue({ ...detail, special_floor_count: 0, idempotency_replayed: false });
  });

  it("完整规则仍由草稿校验，第一步辅助函数保持可用", () => {
    const draft = { ...createDefaultBuildingDraft(), name: "甲楼" };
    expect(validateBuildingStep(draft, 1).ok).toBe(true);
    expect(validateBuildingStep(draft, 2).ok).toBe(false);
    draft.unitCount = "100";
    expect(validateBuildingStep(draft, 1).ok).toBe(false);
  });
  it("导入结构只读，不伪装成统一每层户数", () => {
    expect(savedBuildingRules(detail)).toContainEqual({ label: "默认每层户数", value: "以导入明细为准" });
  });
  it("一次保存先预览再创建，成功后再次点击不重复保存", async () => {
    const { wizard, stop } = await setup();
    await fillAndSave(wizard);
    expect(previewBuilding).toHaveBeenCalledTimes(1);
    expect(createBuilding).toHaveBeenCalledTimes(1);
    expect(createBuilding).toHaveBeenCalledWith(expect.objectContaining({
      preview_fingerprint: prepared.preview_fingerprint,
      units: [{ unit_no: 1, name: "1单元" }],
    }));
    expect(wizard.saved.value).toBe(true);
    await wizard.submit();
    expect(createBuilding).toHaveBeenCalledTimes(1);
    stop();
  });
  it("新建楼栋按填写的单元数生成多个单元", async () => {
    const { wizard, stop } = await setup();
    wizard.draft.value.unitCount = "5";
    Object.assign(wizard.draft.value, { name: "甲楼", startFloor: "1", highestFloor: "2", defaultRoomsPerFloor: "2" });
    await wizard.submit();
    expect(wizard.previewOpen.value).toBe(true);
    await wizard.submit();
    expect(createBuilding).toHaveBeenCalledTimes(1);
    expect(createBuilding).toHaveBeenCalledWith(expect.objectContaining({
      units: [1, 2, 3, 4, 5].map((unitNo) => ({ unit_no: unitNo, name: `${unitNo}单元` })),
    }));
    stop();
  });
  it("返回修改时保留草稿且不创建", async () => {
    const { wizard, stop } = await setup();
    Object.assign(wizard.draft.value, { name: "虚构乙楼", startFloor: "1", highestFloor: "2", defaultRoomsPerFloor: "2" });
    await nextTick();
    await wizard.submit();
    expect(previewBuilding).toHaveBeenCalledTimes(1);
    expect(wizard.previewOpen.value).toBe(true);
    wizard.dismissPreview();
    expect(wizard.previewOpen.value).toBe(false);
    expect(createBuilding).not.toHaveBeenCalled();
    expect(wizard.draft.value.name).toBe("虚构乙楼");
    stop();
  });
  it("缺字段时不预览也不创建", async () => {
    const { wizard, stop } = await setup();
    wizard.draft.value.name = "甲楼";
    await wizard.submit();
    expect(previewBuilding).not.toHaveBeenCalled();
    expect(createBuilding).not.toHaveBeenCalled();
    expect(wizard.saved.value).toBe(false);
    stop();
  });
  it("预览失败保留输入，允许重试", async () => {
    vi.mocked(previewBuilding).mockRejectedValueOnce(new Error("预览暂不可用"));
    const { wizard, stop } = await setup();
    Object.assign(wizard.draft.value, { name: "甲楼", startFloor: "1", highestFloor: "2", defaultRoomsPerFloor: "2" });
    await nextTick();
    await wizard.submit();
    expect(wizard.draft.value.name).toBe("甲楼");
    expect(wizard.saved.value).toBe(false);
    await wizard.submit();
    expect(wizard.previewOpen.value).toBe(true);
    await wizard.submit();
    expect(createBuilding).toHaveBeenCalledTimes(1);
    stop();
  });
  it("保存失败保留草稿", async () => {
    vi.mocked(createBuilding).mockRejectedValueOnce(new Error("保存失败"));
    const { wizard, stop } = await setup();
    await fillAndSave(wizard);
    expect(wizard.draft.value.name).toBe("虚构乙楼");
    expect(wizard.saved.value).toBe(false);
    stop();
  });
  it("编辑只 PATCH 名称和版本，不预览生成或创建", async () => {
    const { wizard, stop } = await setup(true);
    wizard.nameModel.value = "修改名称";
    await wizard.submit();
    expect(updateBuilding).toHaveBeenCalledWith(detail.building_id, { name: "修改名称", version: 7 });
    expect(previewBuilding).not.toHaveBeenCalled();
    expect(createBuilding).not.toHaveBeenCalled();
    expect(wizard.building.value?.generation).toEqual(detail.generation);
    stop();
  });
  it("取消提示选择继续填写时不离开或清除草稿", async () => {
    const { wizard, stop } = await setup();
    wizard.nameModel.value = "未保存的楼栋";
    await nextTick();
    await wizard.cancel();
    expect(uni.showModal).toHaveBeenCalled();
    expect(uni.switchTab).not.toHaveBeenCalled();
    expect(wizard.nameModel.value).toBe("未保存的楼栋");
    stop();
  });
  it("嵌入首页时保存成功关闭弹层，不跳转列表页", async () => {
    const onDismiss = vi.fn();
    const scope = effectScope();
    const wizard = scope.run(() => useBuildingWizard({ embedded: true }))!;
    wizard.setOnDismiss(onDismiss);
    await vi.waitFor(() => expect(wizard.initializing.value).toBe(false));
    await fillAndSave(wizard);
    expect(createBuilding).toHaveBeenCalledTimes(1);
    expect(onDismiss).toHaveBeenCalledTimes(1);
    expect(uni.switchTab).not.toHaveBeenCalled();
    scope.stop();
  });
  it("小区变化后禁止将旧草稿写入新作用域", async () => {
    const { wizard, stop } = await setup();
    Object.assign(wizard.draft.value, { name: "虚构乙楼", startFloor: "1", highestFloor: "2", defaultRoomsPerFloor: "2" });
    await nextTick();
    useScopeStore().communityId = "another-community";
    await wizard.submit();
    expect(wizard.pageState.value).toBe("no-permission");
    expect(createBuilding).not.toHaveBeenCalled();
    stop();
  });
  it("服务端拒绝写入后阻止再次提交", async () => {
    const { wizard, stop } = await setup();
    vi.mocked(createBuilding).mockRejectedValue(new ApiClientError({ statusCode: 403, code: "FORBIDDEN", message: "无权限", requestId: "test", details: {} }));
    await fillAndSave(wizard);
    await wizard.submit();
    expect(wizard.pageState.value).toBe("no-permission");
    expect(createBuilding).toHaveBeenCalledTimes(1);
    stop();
  });
});
