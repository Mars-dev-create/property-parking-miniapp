<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import {
  listGroupAssets,
  type GroupAssetOption,
  type GroupAssetType,
} from "@/services/groups";

const props = withDefaults(
  defineProps<{
    groupId: string;
    assetType: GroupAssetType;
    title: string;
    selectedIds: string[];
    disabled?: boolean;
  }>(),
  { disabled: false },
);

const emit = defineEmits<{
  (event: "update:selectedIds", value: string[]): void;
}>();

const items = ref<GroupAssetOption[]>([]);
const query = ref("");
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const loading = ref(false);
const initialized = ref(false);
const selectedOnly = ref(false);
const errorMessage = ref("");
const cache = new Map<string, GroupAssetOption>();
let requestVersion = 0;
const MAX_RETAINED_OPTIONS = 200;

const selectedSet = computed(() => new Set(props.selectedIds));
const isDisabled = computed(() => props.disabled === true);
const visibleItems = computed(() =>
  selectedOnly.value
    ? items.value.filter((item) => selectedSet.value.has(item.id))
    : items.value,
);

function readableError(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : `${props.title}选项加载失败，请稍后重试`;
}

function matchesQuery(item: GroupAssetOption): boolean {
  const normalized = query.value.trim().toLocaleLowerCase("zh-CN");
  return !normalized || item.name.toLocaleLowerCase("zh-CN").includes(normalized);
}

function mergeUnique(options: readonly GroupAssetOption[]): GroupAssetOption[] {
  const merged = new Map<string, GroupAssetOption>();
  for (const option of options) merged.set(option.id, option);
  if (selectedOnly.value) {
    for (const option of cache.values()) {
      if (selectedSet.value.has(option.id) && matchesQuery(option)) {
        merged.set(option.id, option);
      }
    }
  }
  return [...merged.values()].slice(-MAX_RETAINED_OPTIONS);
}

async function loadOptions(options: { append?: boolean } = {}) {
  const append = options.append === true;
  if (loading.value || (append && (!hasMore.value || !nextCursor.value))) return;
  const version = ++requestVersion;
  loading.value = true;
  errorMessage.value = "";
  if (!append) {
    nextCursor.value = null;
    hasMore.value = false;
  }
  try {
    const page = await listGroupAssets(props.groupId, {
      asset_type: props.assetType,
      page_size: 20,
      ...(append && nextCursor.value ? { cursor: nextCursor.value } : {}),
      ...(query.value.trim() ? { query: query.value.trim() } : {}),
      ...(selectedOnly.value ? { selected_only: true } : {}),
    });
    if (version !== requestVersion) return;
    for (const item of page.items) cache.set(item.id, item);
    items.value = mergeUnique(append ? [...items.value, ...page.items] : page.items);
    nextCursor.value = page.next_cursor;
    hasMore.value = page.has_more;
    initialized.value = true;
  } catch (error) {
    if (version === requestVersion) errorMessage.value = readableError(error);
  } finally {
    if (version === requestVersion) loading.value = false;
  }
}

function applySearch() {
  void loadOptions();
}

function clearSearch() {
  if (!query.value) return;
  query.value = "";
  void loadOptions();
}

function toggleSelectedOnly() {
  selectedOnly.value = !selectedOnly.value;
  void loadOptions();
}

function toggleAsset(item: GroupAssetOption) {
  if (isDisabled.value) return;
  const selected = selectedSet.value.has(item.id);
  if (!selected && item.status !== "active") return;
  emit(
    "update:selectedIds",
    selected
      ? props.selectedIds.filter((id) => id !== item.id)
      : [...props.selectedIds, item.id],
  );
}

function statusLabel(status: string): string {
  return (
    {
      active: "使用中",
      inactive: "已停用",
      archived: "已归档",
    }[status] ?? status
  );
}

onMounted(() => void loadOptions());
onUnmounted(() => {
  requestVersion += 1;
});
</script>

<template>
  <section class="asset-selector" :data-testid="`group-assets-${assetType}`">
    <view class="asset-selector__heading">
      <view>
        <text class="asset-selector__title">{{ title }}</text>
        <text class="asset-selector__summary">已选 {{ selectedIds.length }} 项 · 每次加载 20 项</text>
      </view>
      <AppButton
        :block="false"
        :variant="selectedOnly ? 'primary' : 'secondary'"
        :disabled="isDisabled"
        @click="toggleSelectedOnly"
      >
        {{ selectedOnly ? "查看全部" : "只看已选" }}
      </AppButton>
    </view>

    <view class="asset-selector__search">
      <AppFormField
        v-model="query"
        :label="`搜索${title}`"
        :placeholder="`输入${title}名称`"
        :disabled="isDisabled"
      />
      <view class="asset-selector__search-actions">
        <AppButton variant="secondary" :disabled="isDisabled || !query" @click="clearSearch">
          清除
        </AppButton>
        <AppButton :loading="loading" :disabled="isDisabled" @click="applySearch">
          搜索
        </AppButton>
      </view>
    </view>

    <view v-if="errorMessage" class="asset-selector__feedback asset-selector__feedback--error">
      <text>{{ errorMessage }}</text>
      <AppButton :block="false" variant="secondary" :disabled="isDisabled" @click="loadOptions()">
        重试
      </AppButton>
    </view>
    <text v-else-if="loading && !initialized" class="asset-selector__feedback">
      正在加载{{ title }}…
    </text>
    <text v-else-if="!visibleItems.length" class="asset-selector__feedback">
      {{ selectedOnly ? `当前没有符合条件的已选${title}` : `没有找到符合条件的${title}` }}，可调整关键词或筛选。
    </text>

    <view v-else class="asset-selector__options">
      <button
        v-for="item in visibleItems"
        :key="item.id"
        class="asset-option"
        :class="{
          'asset-option--selected': selectedSet.has(item.id),
          'asset-option--disabled': item.status === 'archived' && !selectedSet.has(item.id),
        }"
        :disabled="isDisabled || (item.status === 'archived' && !selectedSet.has(item.id))"
        @click="toggleAsset(item)"
      >
        <view class="asset-option__copy">
          <text class="asset-option__title">{{ item.name }}</text>
          <text class="asset-option__meta">{{ statusLabel(item.status) }}</text>
        </view>
        <text class="asset-option__state">{{ selectedSet.has(item.id) ? "已选择" : "选择" }}</text>
      </button>
    </view>

    <AppButton
      v-if="hasMore"
      class="asset-selector__more"
      variant="secondary"
      :loading="loading"
      :disabled="isDisabled"
      @click="loadOptions({ append: true })"
    >
      加载更多{{ title }}
    </AppButton>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.asset-selector {
  padding-top: $spacing-1-5;
  border-top: 2rpx solid $color-border-subtle;
}

.asset-selector__heading,
.asset-selector__search-actions,
.asset-selector__feedback,
.asset-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1-5;
}

.asset-selector__title,
.asset-option__title {
  display: block;
  color: $color-text-primary;
  font-weight: 700;
}

.asset-selector__title {
  font-size: $font-body;
}

.asset-selector__summary,
.asset-option__meta {
  display: block;
  margin-top: $spacing-half;
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}

.asset-selector__search {
  margin-top: $spacing-1-5;
}

.asset-selector__search-actions {
  margin-top: $spacing-1;
  justify-content: flex-end;
}

.asset-selector__feedback {
  min-height: $touch-min;
  margin-top: $spacing-1-5;
  padding: $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
  background: $color-surface-subtle;
  border-radius: $radius-control;
}

.asset-selector__feedback--error {
  color: $color-error;
  background: $color-error-soft;
}

.asset-selector__options {
  display: grid;
  margin-top: $spacing-1-5;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-1;
}

.asset-option {
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1-5;
  text-align: left;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.asset-option::after {
  border: 0;
}

.asset-option--selected {
  background: $color-primary-soft;
  border-color: $color-primary;
}

.asset-option--disabled {
  opacity: 0.62;
}

.asset-option__copy {
  min-width: 0;
}

.asset-option__title {
  overflow: hidden;
  font-size: $font-small;
  line-height: 38rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-option__state {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
}

.asset-selector__more {
  margin-top: $spacing-1-5;
}

@media (max-width: 600px) {
  .asset-selector__heading {
    align-items: flex-start;
  }

  .asset-selector__options {
    grid-template-columns: 1fr;
  }
}
</style>
