export const ROLE_LABELS: Readonly<Record<string, string>> = {
  OWNER: "负责人",
  GENERAL_MANAGER: "总经理",
  MANAGER: "经理",
  CLERK: "文员",
  ACCOUNTANT: "会计",
  SECURITY_CLEANER: "保洁/保安",
  UTILITY_WORKER: "水电工",
  RESIDENT: "业主",
};

export function roleNames(roleCodes: readonly string[]): string {
  return roleCodes.map((code) => ROLE_LABELS[code] ?? code).join(" · ") || "未分配角色";
}
