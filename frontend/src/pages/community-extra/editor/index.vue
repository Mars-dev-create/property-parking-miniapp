<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  createCommunity,
  getCommunity,
  updateCommunity,
} from "@/services/communities";
import { rememberScope } from "@/services/scope-preferences";
import {
  bindAvailableScope,
  listAvailableScopes,
} from "@/services/scopes";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

useProtectedPage();

const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const loading = ref(false);
const submitting = ref(false);
const errorMessage = ref("");
const communityId = ref("");
const editingVersion = ref(0);
const advancedOpen = ref(false);
const draft = reactive({
  name: "",
  cityCode: "",
  address: "",
  timezone: "Asia/Shanghai",
  reason: "",
});

const isEdit = computed(() => Boolean(communityId.value));
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && isEdit.value && !draft.name) return "error" as const;
  if (!scopeStore.hasPermission("community.manage")) return "no-permission" as const;
  return null;
});

function goBack() {
  uni.navigateBack();
}

function resetDraft() {
  draft.name = "";
  draft.cityCode = "";
  draft.address = "";
  draft.timezone = "Asia/Shanghai";
  draft.reason = "";
  editingVersion.value = 0;
  advancedOpen.value = false;
  errorMessage.value = "";
}

async function loadDetail(id: string) {
  loading.value = true;
  errorMessage.value = "";
  try {
    const detail = await getCommunity(id);
    communityId.value = detail.community_id;
    editingVersion.value = detail.version;
    draft.name = detail.name;
    draft.cityCode = detail.city_code ?? "";
    draft.address = detail.address ?? "";
    draft.timezone = detail.timezone;
    advancedOpen.value = Boolean(detail.city_code || detail.address);
  } catch (error) {
    errorMessage.value =
      error instanceof ApiClientError ? error.message : "小区资料加载失败";
  } finally {
    loading.value = false;
  }
}

onLoad(async (query) => {
  const id = typeof query?.community_id === "string" ? query.community_id : "";
  resetDraft();
  if (id) {
    communityId.value = id;
    await loadDetail(id);
  }
});

async function submit() {
  if (submitting.value || loading.value) return;
  const name = draft.name.trim().replace(/\s+/g, " ");
  if (name.length < 2) {
    errorMessage.value = "小区名称至少需要 2 个字符";
    return;
  }
  if (isEdit.value && draft.reason.trim().length < 2) {
    errorMessage.value = "编辑小区需要填写至少 2 个字符的原因";
    return;
  }
  submitting.value = true;
  errorMessage.value = "";
  try {
    const input = {
      name,
      city_code: draft.cityCode.trim() || null,
      address: draft.address.trim() || null,
      timezone: draft.timezone.trim() || "Asia/Shanghai",
    };
    if (!isEdit.value) {
      const created = await createCommunity(input);
      const nextScopes = await listAvailableScopes();
      const createdScope = nextScopes.find(
        (scope) =>
          scope.tenant_id === scopeStore.tenantId && scope.community_id === created.community_id,
      );
      if (!createdScope) throw new Error("创建成功，但新小区访问范围尚未生效");
      await bindAvailableScope(createdScope, scopeStore);
      rememberScope(sessionStore.userId, createdScope);
      uni.showToast({ title: "小区已创建并切换", icon: "none" });
      setTimeout(() => uni.switchTab({ url: "/pages/building/index" }), 350);
    } else {
      await updateCommunity(communityId.value, {
        ...input,
        expected_version: editingVersion.value,
        reason: draft.reason.trim(),
      });
      uni.showToast({ title: "小区资料已保存", icon: "none" });
      setTimeout(() => uni.navigateBack(), 350);
    }
  } catch (error) {
    errorMessage.value =
      error instanceof ApiClientError ? error.message : "小区操作未完成，请重试";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <AppPage
    :state="pageState"
    state-title="正在加载小区资料"
    state-description="当前账号无权管理小区。"
    @state-action="communityId ? loadDetail(communityId) : undefined"
  >
    <view v-if="communityId || !isEdit" class="community-panel" data-testid="community-editor">
      <view class="community-panel__heading">
        <view>
          <text class="community-panel__title">{{ isEdit ? "编辑小区资料" : "新增小区" }}</text>
          <text class="community-panel__description">名称是唯一必填项，保存后权限仍由服务端工作范围决定。</text>
        </view>
      </view>
      <AppNotice
        v-if="errorMessage"
        tone="error"
        title="小区操作未完成"
        :description="errorMessage"
      />
      <AppFormField
        v-model="draft.name"
        label="小区名称"
        placeholder="例如：晨光花园二期"
        :maxlength="100"
        :disabled="Boolean(submitting) || loading"
      />
      <button
        class="community-advanced-toggle"
        :aria-expanded="advancedOpen"
        @click="advancedOpen = !advancedOpen"
      >
        <view>
          <text>更多资料（可选）</text>
          <text>城市、地址和业务时区</text>
        </view>
        <text>{{ advancedOpen ? "收起" : "展开" }}</text>
      </button>
      <view v-if="advancedOpen" class="community-panel__grid">
        <AppFormField v-model="draft.cityCode" label="城市代码" placeholder="例如：110105" :maxlength="20" />
        <AppFormField v-model="draft.timezone" label="业务时区" placeholder="Asia/Shanghai" :maxlength="64" />
        <view class="community-panel__wide">
          <AppFormField v-model="draft.address" label="详细地址" placeholder="可选，服务端加密保存" :maxlength="200" />
        </view>
      </view>
      <AppFormField
        v-if="isEdit"
        v-model="draft.reason"
        label="修改原因"
        placeholder="例如：补充小区地址"
        :maxlength="200"
      />
      <view class="community-panel__actions">
        <AppButton variant="secondary" :block="false" @click="goBack">取消</AppButton>
        <AppButton
          :block="false"
          :loading="submitting"
          data-testid="submit-community"
          @click="submit"
        >{{ isEdit ? "保存资料" : "创建并进入" }}</AppButton>
      </view>
    </view>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.community-panel {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

.community-panel__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-2;
}

.community-panel__heading > view {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.community-panel__title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 750;
  line-height: 44rpx;
}

.community-panel__description {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.community-panel__close {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 0;
}

.community-panel__close::after {
  border: 0;
}

.community-advanced-toggle {
  display: flex;
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1 $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  text-align: left;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.community-advanced-toggle::after {
  border: 0;
}

.community-advanced-toggle > view {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2rpx;
}

.community-advanced-toggle > view text:first-child {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
}

.community-advanced-toggle > view text:last-child,
.community-advanced-toggle > text {
  color: $color-text-muted;
  font-size: $font-caption;
}

.community-panel__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-2;
}

.community-panel__wide {
  grid-column: 1 / -1;
}

.community-panel__actions {
  display: flex;
  justify-content: flex-end;
  gap: 24rpx;
}
</style>
