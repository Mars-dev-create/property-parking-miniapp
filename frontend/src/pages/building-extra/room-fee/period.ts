/** 物业费账期：后端要求两端都是每月 1 号，并按首日逐月展开成账单。 */
export function monthFirstDay(year: number, month: number): string {
  return `${year}-${String(month).padStart(2, "0")}-01`;
}

export function propertyFeePeriod(
  target: { year: number; month: number },
  wholeYear: boolean,
): { start: string; end: string } {
  if (!wholeYear) {
    const month = monthFirstDay(target.year, target.month);
    return { start: month, end: month };
  }
  return {
    start: monthFirstDay(target.year, 1),
    end: monthFirstDay(target.year, 12),
  };
}
