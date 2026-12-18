import type { UtilityType } from "@/services/utilities";

/** 表计读数只认已生效账单：已作废、已更正的版本都不代表当前读数。 */
export type UtilityReadingRecord = {
  meter_id: string;
  utility_type: UtilityType;
  billing_year: number;
  billing_month: number;
  current_reading: string;
  reading_status: string;
};

export type UtilityReadingMeter = {
  meter_id: string;
  utility_type: UtilityType;
  meter_number: string | null;
  initial_reading: string;
};

export function utilityUnitLabel(type: UtilityType): string {
  return type === "water" ? "吨" : "度";
}

export function latestIssuedMeterRecord<T extends UtilityReadingRecord>(
  records: ReadonlyArray<T>,
  meter: { meter_id: string; utility_type: UtilityType },
): T | null {
  return (
    records
      .filter(
        (record) =>
          record.meter_id === meter.meter_id &&
          record.utility_type === meter.utility_type &&
          record.reading_status === "issued",
      )
      .sort(
        (left, right) =>
          right.billing_year - left.billing_year ||
          right.billing_month - left.billing_month,
      )[0] ?? null
  );
}

/**
 * 表计上的数字必须说清口径：有账单时是当前读数，没有账单时不能拿初始读数冒充读数。
 */
export function meterReadingText(
  meter: UtilityReadingMeter,
  records: ReadonlyArray<UtilityReadingRecord>,
): string {
  const record = latestIssuedMeterRecord(records, meter);
  if (record) {
    return `读数 ${record.current_reading}${utilityUnitLabel(meter.utility_type)}`;
  }
  return "尚未抄表";
}

/** 副行补充数字的来历：账期，或者尚未出账时的初始读数。 */
export function meterReadingMetaText(
  meter: UtilityReadingMeter,
  records: ReadonlyArray<UtilityReadingRecord>,
): string {
  const parts = [`表号 ${meter.meter_number?.trim() || "未登记"}`];
  const record = latestIssuedMeterRecord(records, meter);
  if (record) {
    parts.push(`${record.billing_year}年${record.billing_month}月`);
    return parts.join(" · ");
  }
  const initial = meter.initial_reading?.trim() ?? "";
  const initialValue = Number(initial);
  if (initial && Number.isFinite(initialValue) && initialValue !== 0) {
    parts.push(`初始读数 ${initial}${utilityUnitLabel(meter.utility_type)}`);
  }
  return parts.join(" · ");
}
