<script setup lang="ts">
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import ShopSubjectsSection from "@/pages/shop-extra/components/ShopSubjectsSection.vue";
import { TENANT_RELATION_OPTIONS, shopTenantBindings } from "@/pages/shop/model";
import { useShopSubjectPage } from "@/pages/shop-extra/useShopSubjectPage";

const {
  shopId,
  action,
  items,
  canWrite,
  shopNo,
  pageState,
  errorMessage,
  ready,
  goBack,
  load,
  showSuccess,
} = useShopSubjectPage({
  filterItems: shopTenantBindings,
  loadErrorFallback: "租户信息加载失败，请稍后重试",
});
</script>

<template>
  <RoomRegisterPageShell
    :title="shopNo ? `租户信息 · ${shopNo}` : '租户信息'"
    :page-state="pageState"
    state-title="正在读取租户信息"
    :state-description="errorMessage || '加载失败'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :show-save="false"
    @back="goBack"
    @state-action="load"
  >
    <ShopSubjectsSection
      v-if="ready"
      :shop-id="shopId"
      :items="items"
      :editable="canWrite"
      title="租户信息"
      entry-label="租户信息"
      empty-hint="还没有登记租户。可以先添加租户信息，或绑定已有主体。"
      hide-heading
      :relation-options="TENANT_RELATION_OPTIONS"
      :initial-operation="action"
      :auto-edit-single="false"
      @refresh="load"
      @success="showSuccess"
    />
  </RoomRegisterPageShell>
</template>
