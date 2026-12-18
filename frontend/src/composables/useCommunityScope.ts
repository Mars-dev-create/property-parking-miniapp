import { computed, ref, watch } from "vue";

import { rememberScope } from "@/services/scope-preferences";
import {
  bindAvailableScope,
  listAvailableScopes,
  type AvailableScope,
} from "@/services/scopes";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

export type CommunityScopeOption = {
  key: string;
  name: string;
  meta: string;
  active: boolean;
  scope: AvailableScope;
};

export function useCommunityScope(onChanged?: () => Promise<void> | void) {
  const scopeStore = useScopeStore();
  const sessionStore = useSessionStore();
  const scopes = ref<AvailableScope[]>([]);
  const loading = ref(false);
  const open = ref(false);
  /** 并发拉取时只认最后一次，避免慢响应回滚列表。 */
  let loadToken = 0;

  const tenantScopes = computed(() =>
    scopes.value.filter((scope) => scope.tenant_id === scopeStore.tenantId),
  );
  const visible = computed(
    () => scopeStore.hasActiveScope && tenantScopes.value.length > 0,
  );
  const currentName = computed(
    () =>
      tenantScopes.value.find((scope) => scope.community_id === scopeStore.communityId)
        ?.community_name ?? "",
  );
  const scopeOptions = computed<CommunityScopeOption[]>(() =>
    tenantScopes.value.map((scope) => ({
      key: scope.community_id,
      name: scope.community_name,
      meta:
        scope.community_id === scopeStore.communityId
          ? "当前"
          : `${scope.permissions.length} 项权限`,
      active: scope.community_id === scopeStore.communityId,
      scope,
    })),
  );

  async function loadScopes() {
    // 功能预览没有正式会话，小区候选必须走本地演示数据。
    if (sessionStore.developmentPreview) return;
    if (!scopeStore.hasActiveScope || !scopeStore.tenantId) return;
    const token = ++loadToken;
    loading.value = true;
    try {
      const next = await listAvailableScopes();
      // 只让最后一次请求落地，慢响应不能把新列表覆盖回旧的。
      if (token === loadToken) scopes.value = next;
    } catch {
      // 失败保留上一次的成功结果：清空会让左上角的切换入口直接消失。
    } finally {
      if (token === loadToken) loading.value = false;
    }
  }

  // 会话恢复是异步的：冷启动 onShow 时可能尚未绑定作用域，监听恢复完成后再拉取。
  watch(
    () => scopeStore.hasActiveScope,
    (active) => {
      if (active && scopes.value.length === 0) void loadScopes();
    },
    { immediate: true },
  );

  function toggleOpen() {
    if (!visible.value) return;
    const next = !open.value;
    open.value = next;
    // 每次展开都重新拉：小区列表会随会话与授权变化，用缓存会出现“只显示一个小区”。
    if (next) void loadScopes();
  }

  async function switchCommunity(scope: AvailableScope) {
    open.value = false;
    if (scope.community_id === scopeStore.communityId) return;
    try {
      await bindAvailableScope(scope, scopeStore);
      rememberScope(sessionStore.userId, scope);
      if (onChanged) await onChanged();
      uni.showToast({ title: `已进入${scope.community_name}`, icon: "none" });
    } catch {
      uni.showToast({ title: "小区切换失败，请重试", icon: "none" });
    }
  }

  return {
    scopeStore,
    tenantScopes,
    scopeOptions,
    visible,
    currentName,
    loading,
    open,
    toggleOpen,
    loadScopes,
    switchCommunity,
  };
}
