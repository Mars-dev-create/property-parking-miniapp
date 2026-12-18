<script setup lang="ts">
import AppIcon from "@/components/base/AppIcon.vue";

export type AppSearchOption = {
  id: string;
  title: string;
  description: string;
  meta: string;
};

withDefaults(
  defineProps<{
    query: string;
    label: string;
    placeholder: string;
    help?: string;
    emptyText?: string;
    results: readonly AppSearchOption[];
    selectedId?: string;
    loading?: boolean;
    disabled?: boolean;
    searched?: boolean;
  }>(),
  {
    help: "",
    emptyText: "没有找到可绑定的业务数据",
    selectedId: "",
    loading: false,
    disabled: false,
    searched: false,
  },
);

const emit = defineEmits<{
  "update:query": [value: string];
  search: [];
  select: [id: string];
}>();

type InputEvent = { detail: { value: string } };

function handleInput(event: unknown) {
  emit("update:query", (event as InputEvent).detail.value);
}
</script>

<template>
  <view class="app-search">
    <text class="app-search__label">{{ label }}</text>
    <view class="app-search__control">
      <view class="app-search__input-wrap">
        <AppIcon name="magnifying-glass" tone="muted" :size="20" decorative />
        <input
          class="app-search__input"
          :value="query"
          :placeholder="placeholder"
          :disabled="disabled ?? false"
          confirm-type="search"
          @input="handleInput"
          @confirm="emit('search')"
        />
      </view>
      <view
        class="app-search__button"
        :class="{ 'app-search__button--disabled': (disabled ?? false) || (loading ?? false) }"
        role="button"
        aria-label="搜索"
        @click="(disabled ?? false) || (loading ?? false) ? undefined : emit('search')"
      >
        {{ loading ? "搜索中" : "搜索" }}
      </view>
    </view>
    <text v-if="help" class="app-search__help">{{ help }}</text>

    <view v-if="results.length" class="app-search__results" role="list">
      <view
        v-for="item in results"
        :key="item.id"
        class="app-search__result"
        :class="{
          'app-search__result--selected': selectedId === item.id,
          'app-search__result--disabled': disabled ?? false,
        }"
        role="button"
        @click="disabled ? undefined : emit('select', item.id)"
      >
        <view class="app-search__result-copy">
          <text class="app-search__result-title">{{ item.title }}</text>
          <text v-if="item.description" class="app-search__result-description">
            {{ item.description }}
          </text>
          <text v-if="item.meta" class="app-search__result-meta">{{ item.meta }}</text>
        </view>
        <AppIcon
          :name="selectedId === item.id ? 'check-circle' : 'arrow-right'"
          :tone="selectedId === item.id ? 'success' : 'muted'"
          :size="22"
          decorative
        />
      </view>
    </view>
    <view v-else-if="searched && !loading" class="app-search__empty">
      <text>{{ emptyText }}</text>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.app-search {
  display: flex;
  width: 100%;
  flex-direction: column;
  gap: $spacing-1;
}

.app-search__label {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 600;
  line-height: 40rpx;
}

.app-search__control,
.app-search__input-wrap,
.app-search__result {
  display: flex;
  align-items: center;
}

.app-search__control {
  gap: $spacing-1;
}

.app-search__input-wrap {
  min-width: 0;
  min-height: $control-height;
  padding: 0 $spacing-1-5;
  flex: 1;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-md;
}

.app-search__input-wrap:focus-within {
  border-color: $color-primary;
  box-shadow: $shadow-focus;
}

.app-search__input {
  min-width: 0;
  height: $control-height;
  flex: 1;
  color: $color-text-primary;
  font-size: $font-body-large;
}

.app-search__button {
  display: flex;
  flex: 0 0 auto;
  min-width: $touch-min;
  min-height: $control-height;
  padding: 0 $spacing-2;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 44rpx;
  background: $color-surface;
  border: 2rpx solid $color-primary;
  border-radius: $radius-control;
}

.app-search__button--disabled {
  color: $color-text-muted;
  background: $color-surface-subtle;
  border-color: $color-border;
  pointer-events: none;
}

.app-search__help,
.app-search__result-description,
.app-search__result-meta,
.app-search__empty {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 36rpx;
}

.app-search__results {
  margin-top: $spacing-1;
  border-top: 2rpx solid $color-border;
}

.app-search__result {
  width: 100%;
  min-height: 128rpx;
  margin: 0;
  padding: $spacing-1-5 $spacing-1;
  justify-content: space-between;
  gap: $spacing-2;
  text-align: left;
  background: transparent;
  border-bottom: 2rpx solid $color-border;
  border-radius: 0;
}

.app-search__result--selected {
  background: $color-success-soft;
}

.app-search__result--disabled {
  pointer-events: none;
  opacity: 0.6;
}

.app-search__result-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.app-search__result-title {
  color: $color-text-primary;
  font-size: $font-body-large;
  font-weight: 700;
  line-height: 42rpx;
}

.app-search__result-description,
.app-search__result-meta {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.app-search__empty {
  padding: $spacing-2;
  text-align: center;
  background: $color-surface-subtle;
  border-radius: $radius-md;
}

@media (max-width: 360px) {
  .app-search__control {
    align-items: stretch;
    flex-direction: column;
  }

  .app-search__button {
    width: 100%;
  }
}
</style>
