import { validateBuildingDraft, type BuildingDraft } from "./model";
import type { BuildingDetail } from "@/services/buildings";

export const BUILDING_STEPS = ["基本信息", "楼层户号规则", "结构预览", "确认保存"] as const;

export function validateBuildingStep(draft: BuildingDraft, step: number) {
  const result = validateBuildingDraft(draft);
  if (!result.ok && (step > 1 || result.field === "name" || result.field === "unitCount")) return result;
  return { ok: true } as const;
}

export function savedBuildingRules(building: BuildingDetail) {
  const generation = building.generation;
  return [
    { label: "生成方式", value: generation.mode === "explicit" ? "逐户导入（保留原结构）" : "按规则生成" },
    { label: "单元数", value: String(building.unit_count) },
    { label: "楼层范围", value: `${generation.start_floor} 至 ${generation.highest_floor} 层` },
    { label: "默认每层户数", value: generation.mode === "explicit" ? "以导入明细为准" : `${generation.default_rooms_per_floor} 户/层` },
    { label: "房号样式", value: generation.numbering_style === "floor_dash_sequence" ? "楼层-序号" : "楼层序号" },
    { label: "剔除层", value: generation.skipped_floors.join("、") || "无" },
    { label: "剔除房号", value: generation.excluded_room_numbers?.join("、") || "无" },
    { label: "特殊楼层规则", value: `${generation.floor_overrides.length} 条（保留不变）` },
  ];
}
