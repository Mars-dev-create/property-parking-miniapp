export type UtilityPeriodBill = {
  record_id: string;
  billing_year: number;
  billing_month: number;
  previous_reading: string;
  current_reading: string;
  unit_price: string;
  amount_paid: string;
};

export type UtilityPeriodPlan = {
  mode: "create" | "correct" | "blocked";
  recordId: string | null;
  previous: string;
  notice: string;
  reading: string;
  price: string;
  needsReversal: boolean;
};

function comparePeriod(
  year: number,
  month: number,
  otherYear: number,
  otherMonth: number,
): number {
  return year * 12 + month - (otherYear * 12 + otherMonth);
}

export type UtilityChargeForm = "reading" | "amount" | "none";

export function chargeFormForKind(kind: "manual" | "fixed" | "property"): UtilityChargeForm {
  if (kind === "fixed") return "amount";
  if (kind === "property") return "none";
  return "reading";
}

export function nextFixedReading(previous: string): string {
  const scaled = Math.round(Number(previous) * 1000);
  const base = Number.isFinite(scaled) ? scaled : 0;
  return ((base + 1000) / 1000).toFixed(3);
}

export function readingCharge(
  usageInput: string,
  price: string,
): { usage: string; amount: string } | null {
  if (!/^\d{1,11}(?:\.\d{1,3})?$/.test(usageInput.trim())) return null;
  if (!/^\d{1,8}(?:\.\d{1,4})?$/.test(price.trim()) || Number(price) <= 0) return null;
  const usage = Number(usageInput);
  if (!Number.isFinite(usage) || usage <= 0) return null;
  return { usage: usage.toFixed(3), amount: (usage * Number(price)).toFixed(2) };
}

export function readingOnTop(previous: string, usage: string): string {
  const base = Math.round(Number(previous) * 1000);
  const extra = Math.round(Number(usage) * 1000);
  const start = Number.isFinite(base) ? base : 0;
  const add = Number.isFinite(extra) ? extra : 0;
  return ((start + add) / 1000).toFixed(3);
}

export function utilityYearChoices(currentYear: number): number[] {
  const last = Math.max(currentYear, 2000) + 1;
  const years: number[] = [];
  for (let year = 2000; year <= last; year += 1) years.push(year);
  return years;
}

export function planUtilityPeriod(input: {
  bills: readonly UtilityPeriodBill[];
  year: number;
  month: number;
  initialReading: string;
  fallbackPrice: string;
}): UtilityPeriodPlan {
  const bills = [...input.bills].sort(
    (left, right) =>
      right.billing_year - left.billing_year || right.billing_month - left.billing_month,
  );
  const matched = bills.find(
    (bill) => bill.billing_year === input.year && bill.billing_month === input.month,
  );
  if (matched) {
    const needsReversal = Number(matched.amount_paid) > 0;
    return {
      mode: "correct",
      recordId: matched.record_id,
      previous: matched.previous_reading,
      notice: needsReversal
        ? "这张账单已有缴费，请先撤销缴费，再修改。"
        : "保存后保留原账单，并按新填写的内容重新出账。",
      reading: matched.current_reading,
      price: matched.unit_price,
      needsReversal,
    };
  }

  const latest = bills[0] ?? null;
  if (
    latest &&
    comparePeriod(input.year, input.month, latest.billing_year, latest.billing_month) <= 0
  ) {
    return {
      mode: "blocked",
      recordId: null,
      previous: latest.current_reading,
      notice: "这个月没有账单。已有更晚账期时不能插入空月，请改选已有月份。",
      reading: "",
      price: latest.unit_price,
      needsReversal: false,
    };
  }

  const gap =
    latest !== null &&
    comparePeriod(input.year, input.month, latest.billing_year, latest.billing_month) > 1;
  return {
    mode: "create",
    recordId: null,
    previous: latest?.current_reading ?? input.initialReading,
    notice: !latest
      ? "各期分开填写，不和以前的读数比较。"
      : gap
        ? `上次账单是 ${latest.billing_year}年${latest.billing_month}月。本月单独计费，不累计以前的用量。`
        : "本月单独计费，不和以前的读数比较。",
    reading: "",
    price: latest?.unit_price ?? input.fallbackPrice,
    needsReversal: false,
  };
}
