import type { MemberStatus } from "@/services/members";

export function memberStatusLabel(status: MemberStatus): string {
  switch (status) {
    case "active":
      return "在职";
    case "suspended":
      return "已停用";
    case "removed":
      return "已移除";
  }
}
