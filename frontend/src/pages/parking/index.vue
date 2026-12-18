<script setup lang="ts">
import { onShareAppMessage } from "@dcloudio/uni-app";
import { ref } from "vue";

import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { useScopeStore } from "@/stores/scope";
import ParkingLayoutWorkspace from "./layout/index.vue";

const workspace = ref<{ refresh: () => Promise<void> } | null>(null);
const scopeStore = useScopeStore();

// 微信右上角转发必须在页面级注册：写进 layout 组件不生效。
// 只分享入口，不携带台账或车牌等业务数据。
onShareAppMessage(() => ({
  title: `${scopeStore.displayCommunityName || "物业管理助手"} · 车位`,
  path: "/pages/parking/index",
}));

usePullDownRefresh(() => workspace.value?.refresh());
</script>

<template>
  <ParkingLayoutWorkspace ref="workspace" page-title="车位" />
</template>
