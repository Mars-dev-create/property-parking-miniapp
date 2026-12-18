<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import { listMemberBuildings, type MemberBuilding } from "@/services/members";

const props = withDefaults(
  defineProps<{
    membershipId: string;
    selectedIds: string[];
    disabled?: boolean;
  }>(),
  { disabled: false },
);

const emit = defineEmits<{
  (event: "update:selectedIds", value: string[]): void;
}>();

const items = ref<MemberBuilding[]>([]);
const query = ref("");
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const loading = ref(false);
const initialized = ref(false);
const selectedOnly = ref(false);
const errorMessage = ref("");
const cache = new Map<string, MemberBuilding>();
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
    : "楼栋选项加载失败，请稍后重试";
}

function matchesQuery(item: MemberBuilding): boolean {
  const normalized = query.value.trim().toLocaleLowerCase("zh-CN");
  return !normalized || item.name.toLocaleLowerCase("zh-CN").includes(normalized);
}

function mergeUnique(options: readonly MemberBuilding[]): MemberBuilding[] {
  const merged = new Map<string, MemberBuilding>();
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
    const page = await listMemberBuildings({
      membership_id: props.membershipId,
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

function toggleBuilding(item: MemberBuilding) {
  if (isDisabled.value) return;
  const selected = selectedSet.value.has(item.id);
  const selectable = item.status === "active";
  if (!selected && !selectable) return;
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
  <section class="building-selector" data-testid="member-building-selector">
    <view class="building-selector__heading">
      <view>
        <text class="building-selector__title">负责楼栋</text>
        <text class="building-selector__summary">
          已选 {{ selectedIds.length }} 栋 · 每次加载 20 栋
        </text>
      </view>
      <AppButton
        :block="false"
        :variant="selectedOnly ? 'primary' : 'secondary'"
        :disabled="isDisabled || loading"
        @click="toggleSelectedOnly"
      >
        {{ selectedOnly ? "查看全部" : "只看已选" }}
      </AppButton>
    </view>

    <view class="building-selector__search">
      <AppFormField
        v-model="query"
        label="搜索楼栋"
        placeholder="输入楼栋名称"
          help="仅使用中的楼栋可新增到成员范围，历史范围仍可解除。"
        :disabled="isDisabled || loading"
      />
      <view class="building-selector__search-actions">
        <AppButton
          variant="secondary"
          :disabled="isDisabled || loading || !query"
          @click="clearSearch"
        >
          清除
        </AppButton>
        <AppButton :loading="loading" :disabled="isDisabled || loading" @click="applySearch">
          搜索
        </AppButton>
      </view>
    </view>

    <view v-if="errorMessage" class="building-selector__feedback building-selector__feedback--error">
      <text>{{ errorMessage }}</text>
      <AppButton :block="false" variant="secondary" :disabled="isDisabled" @click="loadOptions()">
        重试
      </AppButton>
    </view>
    <text v-else-if="loading && !initialized" class="building-selector__feedback">
      正在加载楼栋…
    </text>
    <text v-else-if="!visibleItems.length" class="building-selector__feedback">
      {{ selectedOnly ? "当前没有符合条件的已选楼栋" : "没有找到符合条件的楼栋" }}，可调整关键词或筛选。
    </text>

    <view v-else class="building-selector__options">
      <button
        v-for="item in visibleItems"
        :key="item.id"
        class="building-option"
        :aria-pressed="selectedSet.has(item.id)"
        :class="{
          'building-option--selected': selectedSet.has(item.id),
          'building-option--disabled':
            !selectedSet.has(item.id) && item.status !== 'active',
        }"
        :disabled="
          isDisabled ||
          (!selectedSet.has(item.id) && item.status !== 'active')
        "
        @click="toggleBuilding(item)"
      >
        <view class="building-option__copy">
          <text class="building-option__title">{{ item.name }}</text>
          <text class="building-option__meta">{{ statusLabel(item.status) }}</text>
        </view>
        <text class="building-option__state">
          {{ selectedSet.has(item.id) ? "已选择" : "选择" }}
        </text>
      </button>
    </view>

    <AppButton
      v-if="hasMore"
      class="building-selector__more"
      variant="secondary"
      :loading="loading"
      :disabled="isDisabled || loading"
      @click="loadOptions({ append: true })"
    >
      加载更多楼栋
    </AppButton>
  </section>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.building-selector {
  padding-top: $spacing-1-5;
  border-top: 2rpx solid $color-border-subtle;
}

.building-selector__heading,
.building-selector__search-actions,
.building-selector__feedback,
.building-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1-5;
}

.building-selector__title,
.building-option__title {
  display: block;
  color: $color-text-primary;
  font-weight: 700;
}

.building-selector__title {
  font-size: $font-body;
}

.building-selector__summary,
.building-option__meta {
  display: block;
  margin-top: $spacing-half;
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}

.building-selector__search {
  margin-top: $spacing-1-5;
}

.building-selector__search-actions {
  margin-top: $spacing-1;
  justify-content: flex-end;
}

.building-selector__feedback {
  min-height: $touch-min;
  margin-top: $spacing-1-5;
  padding: $spacing-1-5;
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 38rpx;
  background: $color-surface-subtle;
  border-radius: $radius-control;
}

.building-selector__feedback--error {
  color: $color-error;
  background: $color-error-soft;
}

.building-selector__options {
  display: grid;
  margin-top: $spacing-1-5;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-1;
}

.building-option {
  width: 100%;
  min-height: $touch-min;
  margin: 0;
  padding: $spacing-1-5;
  text-align: left;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border;
  border-radius: $radius-control;
}

.building-option::after {
  border: 0;
}

.building-option--selected {
  background: $color-primary-soft;
  border-color: $color-primary;
}

.building-option--disabled {
  opacity: 0.62;
}

.building-option__copy {
  min-width: 0;
}

.building-option__title {
  overflow: hidden;
  font-size: $font-small;
  line-height: 38rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.building-option__state {
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-small;
  font-weight: 700;
}

.building-selector__more {
  margin-top: $spacing-1-5;
}

@media (max-width: 600px) {
  .building-selector__heading {
    align-items: flex-start;
  }

  .building-selector__options {
    grid-template-columns: 1fr;
  }
}
</style>
