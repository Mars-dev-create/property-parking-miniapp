import { defineStore } from "pinia";

import type { PermissionCode } from "@/domain/assets/types";
import { useScopeStore } from "@/stores/scope";

/**
 * 车位模块的权限入口。
 *
 * 必须转发会话下发的 scopeStore：早先这里把权限写死成全量权限表，且 setAccess 从未被调用，
 * 于是 `can("parking.write")` 恒为真，只读角色在车位模块能看到并提交全部写操作。
 */
export const useAssetContextStore = defineStore("asset-context", () => {
  const scopeStore = useScopeStore();

  function can(permission: PermissionCode): boolean {
    return scopeStore.hasPermission(permission);
  }

  return { can };
});
