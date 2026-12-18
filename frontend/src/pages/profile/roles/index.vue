<script setup lang="ts">
import { onShow } from "@dcloudio/uni-app";
import { ref } from "vue";

import AppPage from "@/components/base/AppPage.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import RoleTemplatesPanel from "@/components/profile/RoleTemplatesPanel.vue";

useProtectedPage();

const panel = ref<InstanceType<typeof RoleTemplatesPanel> | null>(null);
const firstShow = ref(true);

onShow(() => {
  if (firstShow.value) {
    firstShow.value = false;
    return;
  }
  void panel.value?.reload();
});
</script>

<template>
  <AppPage
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
  >
    <RoleTemplatesPanel ref="panel" />
  </AppPage>
</template>
