import type {
  ExplicitParkingSpaceInput,
  ParkingGenerationMode,
  ParkingRuleSegment,
  ParkingSpaceType,
  PreviewParkingLedgerInput,
} from "@/services/parking";

export type ParkingSegmentDraft = {
  id: string;
  floorLabel: string;
  zoneName: string;
  count: string;
  numberPrefix: string;
  startNumber: string;
  numberWidth: string;
};

export type ExplicitParkingSpaceDraft = {
  id: string;
  spaceNo: string;
  floorLabel: string;
  zoneName: string;
  positionOrder: string;
  spaceType: ParkingSpaceType;
  chargingEnabled: boolean;
  mechanicalLevel: "" | "upper" | "middle" | "lower";
  parentSpaceNo: string;
};

export type ParkingOverrideDraft = {
  id: string;
  scope: "floor" | "zone" | "intersection";
  floorLabel: string;
  zoneName: string;
  spaceType: ParkingSpaceType;
  chargingEnabled: boolean;
  mechanicalLevel: "" | "upper" | "middle" | "lower";
};

export type ParkingPreviewDraft = {
  ledgerName: string;
  generationMode: ParkingGenerationMode;
  defaultSpaceType: ParkingSpaceType;
  defaultChargingEnabled: boolean;
  defaultMechanicalLevel: "" | "upper" | "middle" | "lower";
  segments: ParkingSegmentDraft[];
  overrides: ParkingOverrideDraft[];
  explicitSpaces: ExplicitParkingSpaceDraft[];
};

export type ParkingDraftValidation =
  | { ok: true; value: PreviewParkingLedgerInput }
  | { ok: false; field: string; message: string };

export const PARKING_GENERATION_OPTIONS = [
  { value: "rules", label: "批量规则" },
  { value: "explicit", label: "逐个补录" },
] as const;

export const PARKING_SPACE_TYPE_OPTIONS = [
  { value: "normal", label: "普通车位" },
  { value: "tandem", label: "子母车位" },
  { value: "accessible", label: "无障碍车位" },
  { value: "mechanical", label: "机械车位" },
] as const;

export const MECHANICAL_LEVEL_OPTIONS = [
  { value: "upper", label: "上层" },
  { value: "middle", label: "中层" },
  { value: "lower", label: "下层" },
] as const;

export const PARKING_OVERRIDE_SCOPE_OPTIONS = [
  { value: "floor", label: "按楼层覆盖" },
  { value: "zone", label: "按分区覆盖" },
  { value: "intersection", label: "楼层 + 分区覆盖" },
] as const;

let draftSequence = 0;

function nextDraftId(prefix: string): string {
  draftSequence += 1;
  return `${prefix}-${draftSequence}`;
}

export function emptyParkingSegment(): ParkingSegmentDraft {
  return {
    id: nextDraftId("segment"),
    floorLabel: "B1",
    zoneName: "A区",
    count: "20",
    numberPrefix: "A-",
    startNumber: "1",
    numberWidth: "3",
  };
}

export function emptyExplicitParkingSpace(positionOrder = 1): ExplicitParkingSpaceDraft {
  return {
    id: nextDraftId("space"),
    spaceNo: `A-${String(positionOrder).padStart(3, "0")}`,
    floorLabel: "B1",
    zoneName: "A区",
    positionOrder: String(positionOrder),
    spaceType: "normal",
    chargingEnabled: false,
    mechanicalLevel: "",
    parentSpaceNo: "",
  };
}

export function emptyParkingOverride(): ParkingOverrideDraft {
  return {
    id: nextDraftId("override"),
    scope: "intersection",
    floorLabel: "B1",
    zoneName: "A区",
    spaceType: "normal",
    chargingEnabled: false,
    mechanicalLevel: "",
  };
}

export function emptyParkingPreviewDraft(): ParkingPreviewDraft {
  return {
    ledgerName: "地下车库一期",
    generationMode: "rules",
    defaultSpaceType: "normal",
    defaultChargingEnabled: false,
    defaultMechanicalLevel: "",
    segments: [emptyParkingSegment()],
    overrides: [],
    explicitSpaces: [emptyExplicitParkingSpace()],
  };
}

export function parkingSpaceTypeLabel(type: ParkingSpaceType): string {
  return PARKING_SPACE_TYPE_OPTIONS.find((item) => item.value === type)?.label ?? type;
}

export function parkingSegmentSummary(item: ParkingSegmentDraft): string {
  const floor = item.floorLabel.trim() || "未填楼层";
  const zone = item.zoneName.trim() || "未填分区";
  const count = Number(item.count);
  const start = Number(item.startNumber);
  const width = Number(item.numberWidth);
  if (!Number.isInteger(count) || count < 1 || !Number.isInteger(start) || start < 1) {
    return `${floor} · ${zone} · 编号待完善`;
  }
  const safeWidth = Number.isInteger(width) && width > 0 ? Math.min(width, 6) : 1;
  const prefix = item.numberPrefix.trim().replace(/\s+/g, "").toUpperCase();
  const first = `${prefix}${String(start).padStart(safeWidth, "0")}`;
  const last = `${prefix}${String(start + count - 1).padStart(safeWidth, "0")}`;
  return `${floor} · ${zone} · ${first}–${last} · ${count} 位`;
}

function positiveInteger(value: string, maximum: number): number | null {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > maximum) return null;
  return parsed;
}

function validateAttributes(
  spaceType: ParkingSpaceType,
  mechanicalLevel: string,
  field: string,
): { ok: true } | { ok: false; field: string; message: string } {
  if (spaceType === "mechanical" && !mechanicalLevel) {
    return { ok: false, field, message: "机械车位必须选择层位" };
  }
  return { ok: true };
}

function ruleSegment(
  item: ParkingSegmentDraft,
  index: number,
): { ok: true; value: ParkingRuleSegment } | { ok: false; field: string; message: string } {
  const floorLabel = item.floorLabel.trim();
  const zoneName = item.zoneName.trim();
  if (!floorLabel) {
    return { ok: false, field: `segment-${index}-floor`, message: "请输入楼层" };
  }
  if (!zoneName) {
    return { ok: false, field: `segment-${index}-zone`, message: "请输入分区" };
  }
  const count = positiveInteger(item.count, 1000);
  if (count === null) {
    return { ok: false, field: `segment-${index}-count`, message: "数量需为 1–1000" };
  }
  const startNumber = positiveInteger(item.startNumber, 999999);
  if (startNumber === null) {
    return { ok: false, field: `segment-${index}-start`, message: "起始序号需为正整数" };
  }
  const numberWidth = positiveInteger(item.numberWidth, 6);
  if (numberWidth === null) {
    return { ok: false, field: `segment-${index}-width`, message: "编号位数需为 1–6" };
  }
  return {
    ok: true,
    value: {
      floor_label: floorLabel,
      zone_name: zoneName,
      count,
      number_prefix: item.numberPrefix.trim().replace(/\s+/g, "").toUpperCase(),
      start_number: startNumber,
      number_width: numberWidth,
    },
  };
}

function explicitSpace(
  item: ExplicitParkingSpaceDraft,
  index: number,
): { ok: true; value: ExplicitParkingSpaceInput } | { ok: false; field: string; message: string } {
  const spaceNo = item.spaceNo.trim().replace(/\s+/g, "").toUpperCase();
  if (!spaceNo) {
    return { ok: false, field: `space-${index}-number`, message: "请输入车位编号" };
  }
  if (!item.floorLabel.trim()) {
    return { ok: false, field: `space-${index}-floor`, message: "请输入楼层" };
  }
  if (!item.zoneName.trim()) {
    return { ok: false, field: `space-${index}-zone`, message: "请输入分区" };
  }
  const positionOrder = positiveInteger(item.positionOrder, 1000);
  if (positionOrder === null) {
    return { ok: false, field: `space-${index}-order`, message: "顺序需为 1–1000" };
  }
  const attributes = validateAttributes(item.spaceType, item.mechanicalLevel, `space-${index}-level`);
  if (!attributes.ok) return attributes;
  if (item.parentSpaceNo.trim() && !["tandem", "mechanical"].includes(item.spaceType)) {
    return {
      ok: false,
      field: `space-${index}-parent`,
      message: "只有子母或机械车位可以设置父车位",
    };
  }
  return {
    ok: true,
    value: {
      space_no: spaceNo,
      floor_label: item.floorLabel.trim(),
      zone_name: item.zoneName.trim(),
      position_order: positionOrder,
      space_type: item.spaceType,
      charging_enabled: item.chargingEnabled,
      mechanical_level:
        item.spaceType === "mechanical" ? item.mechanicalLevel || null : null,
      parent_space_no: item.parentSpaceNo.trim().replace(/\s+/g, "").toUpperCase() || null,
    },
  };
}

export function validateParkingPreviewDraft(
  draft: ParkingPreviewDraft,
): ParkingDraftValidation {
  const ledgerName = draft.ledgerName.trim().replace(/\s+/g, " ");
  if (!ledgerName) return { ok: false, field: "ledger-name", message: "请输入车库名称" };
  if (ledgerName.length > 80) {
    return { ok: false, field: "ledger-name", message: "车库名称不能超过 80 个字符" };
  }
  if (draft.generationMode === "rules") {
    const attributes = validateAttributes(
      draft.defaultSpaceType,
      draft.defaultMechanicalLevel,
      "default-mechanical-level",
    );
    if (!attributes.ok) return attributes;
    const segments: ParkingRuleSegment[] = [];
    for (const [index, item] of draft.segments.entries()) {
      const result = ruleSegment(item, index);
      if (!result.ok) return result;
      segments.push(result.value);
    }
    const floorOverrides: NonNullable<
      NonNullable<PreviewParkingLedgerInput["rules"]>["floor_overrides"]
    > = [];
    const zoneOverrides: NonNullable<
      NonNullable<PreviewParkingLedgerInput["rules"]>["zone_overrides"]
    > = [];
    const intersectionOverrides: NonNullable<
      NonNullable<PreviewParkingLedgerInput["rules"]>["intersection_overrides"]
    > = [];
    for (const [index, item] of draft.overrides.entries()) {
      if (item.scope !== "zone" && !item.floorLabel.trim()) {
        return {
          ok: false,
          field: `override-${index}-floor`,
          message: "请输入覆盖楼层",
        };
      }
      if (item.scope !== "floor" && !item.zoneName.trim()) {
        return {
          ok: false,
          field: `override-${index}-zone`,
          message: "请输入覆盖分区",
        };
      }
      const overrideAttributes = validateAttributes(
        item.spaceType,
        item.mechanicalLevel,
        `override-${index}-level`,
      );
      if (!overrideAttributes.ok) return overrideAttributes;
      const attributes = {
        space_type: item.spaceType,
        charging_enabled: item.chargingEnabled,
        mechanical_level:
          item.spaceType === "mechanical" ? item.mechanicalLevel || null : null,
      };
      if (item.scope === "floor") {
        floorOverrides.push({ floor_label: item.floorLabel.trim(), ...attributes });
      } else if (item.scope === "zone") {
        zoneOverrides.push({ zone_name: item.zoneName.trim(), ...attributes });
      } else {
        intersectionOverrides.push({
          floor_label: item.floorLabel.trim(),
          zone_name: item.zoneName.trim(),
          ...attributes,
        });
      }
    }
    return {
      ok: true,
      value: {
        ledger_name: ledgerName,
        generation_mode: "rules",
        rules: {
          defaults: {
            space_type: draft.defaultSpaceType,
            charging_enabled: draft.defaultChargingEnabled,
            mechanical_level:
              draft.defaultSpaceType === "mechanical"
                ? draft.defaultMechanicalLevel || null
                : null,
          },
          segments,
          floor_overrides: floorOverrides,
          zone_overrides: zoneOverrides,
          intersection_overrides: intersectionOverrides,
        },
      },
    };
  }
  const spaces: ExplicitParkingSpaceInput[] = [];
  for (const [index, item] of draft.explicitSpaces.entries()) {
    const result = explicitSpace(item, index);
    if (!result.ok) return result;
    spaces.push(result.value);
  }
  return {
    ok: true,
    value: {
      ledger_name: ledgerName,
      generation_mode: "explicit",
      explicit_spaces: spaces,
    },
  };
}

export function parkingDraftFromGeneration(
  generation: PreviewParkingLedgerInput,
): ParkingPreviewDraft {
  const next = emptyParkingPreviewDraft();
  next.ledgerName = generation.ledger_name;
  next.generationMode = generation.generation_mode;
  if (generation.generation_mode === "rules" && generation.rules) {
    const rules = generation.rules;
    next.defaultSpaceType = rules.defaults.space_type;
    next.defaultChargingEnabled = rules.defaults.charging_enabled;
    next.defaultMechanicalLevel = rules.defaults.mechanical_level ?? "";
    next.segments = rules.segments.map((item) => ({
      id: nextDraftId("segment-existing"),
      floorLabel: item.floor_label,
      zoneName: item.zone_name,
      count: String(item.count),
      numberPrefix: item.number_prefix,
      startNumber: String(item.start_number),
      numberWidth: String(item.number_width),
    }));
    const mechanicalLevel = (
      value: "upper" | "middle" | "lower" | null | undefined,
    ): "" | "upper" | "middle" | "lower" => value ?? "";
    next.overrides = [
      ...rules.floor_overrides.map((item) => ({
        id: nextDraftId("override-floor"),
        scope: "floor" as const,
        floorLabel: item.floor_label,
        zoneName: "",
        spaceType: item.space_type ?? "normal",
        chargingEnabled: item.charging_enabled ?? false,
        mechanicalLevel: mechanicalLevel(item.mechanical_level),
      })),
      ...rules.zone_overrides.map((item) => ({
        id: nextDraftId("override-zone"),
        scope: "zone" as const,
        floorLabel: "",
        zoneName: item.zone_name,
        spaceType: item.space_type ?? "normal",
        chargingEnabled: item.charging_enabled ?? false,
        mechanicalLevel: mechanicalLevel(item.mechanical_level),
      })),
      ...rules.intersection_overrides.map((item) => ({
        id: nextDraftId("override-intersection"),
        scope: "intersection" as const,
        floorLabel: item.floor_label,
        zoneName: item.zone_name,
        spaceType: item.space_type ?? "normal",
        chargingEnabled: item.charging_enabled ?? false,
        mechanicalLevel: mechanicalLevel(item.mechanical_level),
      })),
    ];
  } else if (generation.explicit_spaces) {
    next.explicitSpaces = generation.explicit_spaces.map((item) => ({
      id: nextDraftId("space-existing"),
      spaceNo: item.space_no,
      floorLabel: item.floor_label,
      zoneName: item.zone_name,
      positionOrder: String(item.position_order),
      spaceType: item.space_type,
      chargingEnabled: item.charging_enabled,
      mechanicalLevel: item.mechanical_level ?? "",
      parentSpaceNo: item.parent_space_no ?? "",
    }));
  }
  return next;
}
