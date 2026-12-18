<script setup lang="ts">
import { computed } from "vue";

import AppIcon from "@/components/base/AppIcon.vue";
import AppIconButton from "@/components/base/AppIconButton.vue";
import type { AppIconName } from "@/components/base/app-icon";
import type { AddableParkingMapElementType } from "@/domain/parking-map/editor";

export type ParkingMapEditorTool = "select" | AddableParkingMapElementType | "batch";

const props = defineProps<{
  activeTool: ParkingMapEditorTool;
  canUndo: boolean;
  canRedo: boolean;
  saving: boolean;
  publishing: boolean;
  canPublish: boolean;
}>();

const emit = defineEmits<{
  "update:activeTool": [tool: ParkingMapEditorTool];
  undo: [];
  redo: [];
  publish: [];
}>();

interface EditorToolOption {
  key: ParkingMapEditorTool;
  label: string;
}

interface EditorToolGroup {
  key: "building" | "traffic" | "facility" | "annotation";
  label: string;
  icon: AppIconName;
  options: readonly EditorToolOption[];
}

const quickTools: ReadonlyArray<EditorToolOption & { icon: AppIconName }> = [
  { key: "select", label: "选择", icon: "map" },
  { key: "parking-space", label: "车位", icon: "ledger" },
  { key: "batch", label: "批量车位", icon: "ledger" },
];

const toolGroups: readonly EditorToolGroup[] = [
  {
    key: "building",
    label: "建筑",
    icon: "building",
    options: [
      { key: "wall", label: "墙体" },
      { key: "column", label: "柱体" },
      { key: "door", label: "门" },
      { key: "fence", label: "围栏" },
      { key: "building-boundary", label: "建筑边界" },
    ],
  },
  {
    key: "traffic",
    label: "交通",
    icon: "map",
    options: [
      { key: "road", label: "道路" },
      { key: "lane-arrow", label: "车道箭头" },
      { key: "ramp", label: "坡道" },
      { key: "entrance", label: "入口" },
      { key: "exit", label: "出口" },
    ],
  },
  {
    key: "facility",
    label: "设施",
    icon: "entitlement",
    options: [
      { key: "elevator", label: "电梯" },
      { key: "fire-facility", label: "消防设施" },
      { key: "equipment-room", label: "设备房" },
      { key: "guard-booth", label: "岗亭" },
      { key: "toll-gate", label: "收费口" },
    ],
  },
  {
    key: "annotation",
    label: "标注",
    icon: "edit",
    options: [
      { key: "fire-lane", label: "消防通道" },
      { key: "no-parking-zone", label: "禁停区" },
      { key: "pedestrian-zone", label: "人行区" },
      { key: "text", label: "文字" },
      { key: "legend", label: "图例" },
      { key: "custom-marker", label: "自定义标记" },
    ],
  },
];

const activeToolLabel = computed(() => [
  ...quickTools,
  ...toolGroups.flatMap((group) => group.options),
].find((tool) => tool.key === props.activeTool)?.label ?? "选择");

function groupIsActive(group: EditorToolGroup): boolean {
  return group.options.some((tool) => tool.key === props.activeTool);
}

function selectGroupTool(group: EditorToolGroup, event: unknown): void {
  const index = Number((event as { detail?: { value?: unknown } })?.detail?.value);
  const tool = Number.isInteger(index) ? group.options[index] : undefined;
  if (tool) emit("update:activeTool", tool.key);
}
</script>

<template>
  <view class="editor-toolbar">
    <scroll-view class="tool-scroll" scroll-x :show-scrollbar="false">
      <view class="tool-row">
        <button
          v-for="tool in quickTools"
          :key="tool.key"
          :class="['tool-button', { 'tool-button--active': props.activeTool === tool.key }]"
          @click="emit('update:activeTool', tool.key)"
        >
          <AppIcon :name="tool.icon" size="sm" :tone="props.activeTool === tool.key ? 'inverse' : 'secondary'" />
          <text>{{ tool.label }}</text>
        </button>
        <picker
          v-for="group in toolGroups"
          :key="group.key"
          mode="selector"
          :range="group.options"
          range-key="label"
          @change="selectGroupTool(group, $event)"
        >
          <view :class="['tool-button', 'tool-button--group', { 'tool-button--active': groupIsActive(group) }]">
            <AppIcon :name="group.icon" size="sm" :tone="groupIsActive(group) ? 'inverse' : 'secondary'" />
            <text>{{ groupIsActive(group) ? activeToolLabel : group.label }}</text>
          </view>
        </picker>
      </view>
    </scroll-view>
    <view class="history-actions">
      <AppIconButton label="撤销" name="reset" size="sm" variant="ghost" :disabled="!props.canUndo" @click="emit('undo')" />
      <AppIconButton label="重做" name="sync" size="sm" variant="ghost" :disabled="!props.canRedo" @click="emit('redo')" />
      <button class="publish-button" :disabled="props.saving || props.publishing || !props.canPublish" @click="emit('publish')">
        <AppIcon name="confirm" size="sm" tone="inverse" />
        <text>{{ props.saving || props.publishing ? '处理中' : '保存并发布' }}</text>
      </button>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.editor-toolbar { position: sticky; z-index: 5; top: 0; padding: 12rpx 0 2rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: $radius-card; }
.tool-scroll { width: 100%; white-space: nowrap; }
.tool-row { display: inline-flex; gap: 8rpx; padding: 0 12rpx 10rpx; }
.tool-button { display: inline-flex; min-width: 124rpx; min-height: 94rpx; margin: 0; padding: 8rpx 12rpx; flex-direction: column; align-items: center; justify-content: center; gap: 4rpx; color: $color-text-secondary; font-size: 19rpx; line-height: 1.15; background: $color-surface-muted; border: 1rpx solid transparent; border-radius: $radius-control; }
.tool-button text { white-space: nowrap; }
.tool-button--group { box-sizing: border-box; }
.tool-button--active { color: #ffffff; background: $color-primary; border-color: $color-primary; }
.history-actions { display: flex; align-items: center; gap: 8rpx; padding: 0 12rpx 10rpx; }
.history-actions .app-icon-button { flex-basis: $control-hit-min; }
.save-button, .publish-button { display: inline-flex; flex: 1; min-height: $control-hit-min; margin: 0; padding: 0 12rpx; align-items: center; justify-content: center; gap: 6rpx; font-size: 20rpx; font-weight: 700; line-height: $control-hit-min; border-radius: $radius-control; }
.save-button { color: $color-primary-text; background: $color-primary-soft; border: 1rpx solid $color-primary-border; }
.publish-button { color: #ffffff; background: $color-primary; }
.save-button[disabled], .publish-button[disabled] { opacity: .45; }
@media (min-width: 750px) { .editor-toolbar { max-width: 750px; margin: 0 auto; } }
</style>
