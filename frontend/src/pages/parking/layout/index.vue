<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";

import { ApiClientError } from "@/api/response";
import AssetStatusTag from "@/components/assets/AssetStatusTag.vue";
import FilterChips from "@/components/assets/FilterChips.vue";
import PageState from "@/components/assets/PageState.vue";
import ParkingMapCanvas from "@/components/assets/ParkingMapCanvas.vue";
import ParkingSpaceGrid from "@/components/assets/ParkingSpaceGrid.vue";
import SummaryStrip from "@/components/assets/SummaryStrip.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppIconButton from "@/components/base/AppIconButton.vue";
import VipLockedOverlay from "@/components/vip/VipLockedOverlay.vue";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useParkingMapRepository } from "@/composables/useParkingMapRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import {
  PARKING_DISPLAY_LABELS,
  parkingDisplayTone,
} from "@/domain/assets/presentation";
import { getParkingDisplayStatus } from "@/domain/assets/rules";
import type {
  ParkingDisplayStatus,
  ParkingLedgerSummary,
  ParkingSpace,
} from "@/domain/assets/types";
import type { ParkingMapDocument } from "@/domain/parking-map/types";
import {
  buildParkingLedgerCreateUrl,
  buildParkingSubjectRegistrationUrl,
} from "@/pages/parking/layout/navigation";
import {
  SELECTION_PANEL_DRAG_THRESHOLD_PX,
  resolveSelectionPanelCollapsed,
} from "@/pages/parking/layout/selection-panel";
import { useAssetFilterStore } from "@/stores/asset-filters";
import { useParkingLedgerSignalStore } from "@/stores/parking-ledgers";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { rememberScope } from "@/services/scope-preferences";
import {
  bindAvailableScope,
  listAvailableScopes,
  type AvailableScope,
} from "@/services/scopes";

interface SelectionPanelTouchPoint {
  clientY?: number;
  pageY?: number;
}

interface SelectionPanelTouchEvent {
  touches?: ArrayLike<SelectionPanelTouchPoint>;
  changedTouches?: ArrayLike<SelectionPanelTouchPoint>;
}

defineProps<{ pageTitle?: string }>();

useProtectedPage();
const { repository } = useAssetRepository();
const { repository: parkingMapRepository } = useParkingMapRepository();
const filterStore = useAssetFilterStore();
const scopeStore = useScopeStore();
const ledgerSignal = useParkingLedgerSignalStore();
const sessionStore = useSessionStore();

const vip = useVipAccess();

/** 订阅摘要未加载完成时不锁页；加载后仍无 parking.write 才整页锁定。 */
const parkingLocked = computed(
  () =>
    !sessionStore.developmentPreview &&
    vip.summary.value !== null &&
    !vip.can("parking.write"),
);
const nativeNavigationStyle = getNativeNavigationStyle();
const ledgerId = ref("");
const ledgers = ref<ParkingLedgerSummary[]>([]);
const ledger = ref<ParkingLedgerSummary>();
const spaces = ref<ParkingSpace[]>([]);
const parkingMapDocument = ref<ParkingMapDocument>();
const query = ref("");
const viewMode = ref<"map" | "ledger">("ledger");
const levelPickOpen = ref(false);
const isWide = ref(false);
function updateIsWide(): void {
  try {
    isWide.value = uni.getSystemInfoSync().windowWidth >= 700;
  } catch {
    isWide.value = false;
  }
}
updateIsWide();
uni.onWindowResize(updateIsWide);
onUnmounted(() => uni.offWindowResize(updateIsWide));
const selectedSpace = ref<ParkingSpace>();
const selectionPanelCollapsed = ref(false);
const loading = ref(false);
const ledgerListLoading = ref(false);
const availableScopes = ref<AvailableScope[]>([]);
const communityContextLoading = ref(false);
const switchingScopeKey = ref("");
const communityDropdownOpen = ref(false);
let loadVersion = 0;
let selectionPanelDragStartY: number | undefined;
let selectionPanelDragDeltaY = 0;
let ignoreNextGripClick = false;
let initialized = false;
let handledLedgerRevision = 0;

const statusOptions = [
  { label: "全部", value: null },
  { label: "空位", value: "vacant" },
  { label: "已登记", value: "registered" },
  { label: "已预留", value: "reserved" },
  { label: "欠费", value: "overdue" },
  { label: "已停用", value: "inactive" },
] as const;

const currentTenantScopes = computed(() =>
  availableScopes.value.filter((scope) => scope.tenant_id === scopeStore.tenantId),
);

/**
 * 空态要分清三件事：本小区还没有车库、车库还没有车位、以及筛选没命中。
 * 之前一律显示「没有匹配的车位」，在「压根没有车库」时把人引到「清除条件」上，纯属误导。
 */
const emptyState = computed(() => {
  if (!ledgers.value.length) {
    return {
      icon: "ledger" as const,
      title: "还没有车库",
      description: "先新增车库并生成车位，之后这里会显示车位列表。",
      actionLabel: scopeStore.hasPermission("parking.write") ? "新增车库" : "",
    };
  }
  if (!spaces.value.length) {
    return {
      icon: "ledger" as const,
      title: "这个车库还没有车位",
      description: "可以在车库管理里调整楼层与分区，或重新生成车位。",
      actionLabel: scopeStore.hasPermission("parking.write") ? "车库管理" : "",
    };
  }
  return {
    icon: "search" as const,
    title: "没有匹配的车位",
    description: "调整编号或状态筛选后再试。",
    actionLabel: "清除条件",
  };
});

function handleEmptyAction() {
  if (!ledgers.value.length) {
    createLedger();
    return;
  }
  if (!spaces.value.length) {
    editLedger();
    return;
  }
  query.value = "";
  filterStore.parkingDisplayStatus = undefined;
}

const floors = computed(() => ledger.value?.floors.map((item) => item.floorNo) ?? []);
const zones = computed(() => {
  const floor = ledger.value?.floors.find(
    (item) => item.floorNo === filterStore.parkingFloorNo,
  );
  return floor?.zones.map((item) => item.zoneCode) ?? [];
});
const floorOptions = computed(() =>
  floors.value.map((floor) => ({ label: floor, value: floor })),
);
const zoneOptions = computed(() =>
  zones.value.map((zone) => ({ label: `${zone} 分区`, value: zone })),
);

const filteredSpaces = computed(() => {
  const normalized = query.value.trim().toLowerCase();
  return spaces.value.filter(
    (space) =>
      (!filterStore.parkingFloorNo || space.floorNo === filterStore.parkingFloorNo) &&
      (!filterStore.parkingZoneCode || space.zoneCode === filterStore.parkingZoneCode) &&
      (normalized.length === 0 || space.spaceNo.toLowerCase().includes(normalized)) &&
      (!filterStore.parkingDisplayStatus ||
        getParkingDisplayStatus(space) === filterStore.parkingDisplayStatus),
  );
});

const currentAreaSpaces = computed(() =>
  spaces.value.filter(
    (space) =>
      (!filterStore.parkingFloorNo || space.floorNo === filterStore.parkingFloorNo) &&
      (!filterStore.parkingZoneCode || space.zoneCode === filterStore.parkingZoneCode),
  ),
);

const selectedSpaceIsVacant = computed(() => {
  const current = selectedSpace.value;
  if (!current) return false;
  return getParkingDisplayStatus(current) === "vacant";
});

const summaryItems = computed(() => {
  const areaSpaces = currentAreaSpaces.value;
  const total = areaSpaces.length;
  const occupied = areaSpaces.filter((space) => space.occupancyStatus === "occupied").length;
  const vacant = areaSpaces.filter((space) => space.occupancyStatus === "vacant").length;
  const percent = (value: number) => (total ? (value / total) * 100 : 0);
  return [
    {
      label: "总数",
      value: total,
      total,
      display: "count" as const,
    },
    {
      label: "已登记",
      value: occupied,
      total,
      rateLabel: "登记率",
      percent: percent(occupied),
      tone: "blue" as const,
    },
    {
      label: "空位",
      value: vacant,
      total,
      rateLabel: "空置率",
      percent: percent(vacant),
      tone: "green" as const,
    },
  ];
});

async function loadPublishedMap() {
  parkingMapDocument.value = undefined;
  const floorNo = filterStore.parkingFloorNo;
  const zoneCode = filterStore.parkingZoneCode;
  if (!ledgerId.value || !floorNo) return;
  try {
    const summary = await parkingMapRepository.value.findMap({
      ledgerId: ledgerId.value,
      floorNo,
      ...(zoneCode ? { zoneCode } : {}),
    });
    if (!summary?.currentPublishedVersionId) {
      return;
    }
    parkingMapDocument.value =
      await parkingMapRepository.value.getPublishedDocument(summary.id);
  } catch {
    parkingMapDocument.value = undefined;
  }
}

async function load() {
  if (!ledgerId.value) return;
  const requestVersion = ++loadVersion;
  const requestedId = ledgerId.value;
  loading.value = true;
  selectedSpace.value = undefined;
  if (ledger.value?.id !== requestedId) {
    clearSelectedLedgerView();
  }
  try {
    const nextLedger = await repository.value.getParkingLedger(requestedId);
    const nextSpaces = await repository.value.listParkingSpaces({ ledgerId: requestedId });
    if (requestVersion !== loadVersion) return;
    ledger.value = nextLedger;
    spaces.value = nextSpaces;
    if (!filterStore.parkingFloorNo || !floors.value.includes(filterStore.parkingFloorNo)) {
      filterStore.parkingFloorNo = floors.value[0];
    }
    if (!filterStore.parkingZoneCode || !zones.value.includes(filterStore.parkingZoneCode)) {
      filterStore.parkingZoneCode = zones.value[0];
    }
    if (selectedSpace.value) {
      selectedSpace.value = spaces.value.find((item) => item.id === selectedSpace.value?.id);
    }
    await loadPublishedMap();
  } catch (error) {
    if (requestVersion !== loadVersion) return;
    if (ledger.value?.id !== requestedId) {
      clearSelectedLedgerView();
    }
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
    // 列表可能已过期：用户点到的车库在别处被删了，清掉失效 id 并重新选一个。
    if (
      error instanceof ApiClientError &&
      error.statusCode === 404 &&
      ledgerId.value === requestedId
    ) {
      ledgerId.value = "";
      await loadLedgerOptions().catch(() => {});
      if (ledgerId.value) void load();
    }
  } finally {
    if (requestVersion === loadVersion) loading.value = false;
  }
}

async function loadLedgerOptions() {
  ledgerListLoading.value = true;
  try {
    ledgers.value = await repository.value.listParkingLedgers();
    // 选中的车库可能刚在编辑页被删掉：继续留着它，load() 会 404，页面标题还挂着已经不存在的车库
    if (!ledgers.value.some((item) => item.id === ledgerId.value)) {
      ledgerId.value = ledgers.value[0]?.id ?? "";
      clearSelectedLedgerView();
    }
  } catch (error) {
    uni.showToast({ title: getAssetErrorMessage(error), icon: "none" });
  } finally {
    ledgerListLoading.value = false;
  }
}

/** 清空当前车库视图，但不改变车库下拉列表。 */
function clearSelectedLedgerView() {
  ledger.value = undefined;
  spaces.value = [];
  parkingMapDocument.value = undefined;
  selectedSpace.value = undefined;
  filterStore.parkingFloorNo = undefined;
  filterStore.parkingZoneCode = undefined;
  filterStore.parkingDisplayStatus = undefined;
  query.value = "";
}

/** 清空与当前小区强相关的车库/车位状态；换小区与页内切换都走这里。 */
function resetLedgerWorkspace() {
  ledgerId.value = "";
  ledgers.value = [];
  clearSelectedLedgerView();
}

function scopeKeyOf(scope: AvailableScope): string {
  return `${scope.tenant_id}:${scope.community_id}`;
}

async function loadCommunityContext() {
  if (sessionStore.developmentPreview) return;
  if (!scopeStore.hasActiveScope || !scopeStore.tenantId) return;
  communityContextLoading.value = true;
  try {
    availableScopes.value = await listAvailableScopes();
  } catch {
    availableScopes.value = [];
  } finally {
    communityContextLoading.value = false;
  }
}

async function chooseCommunity(scope: AvailableScope) {
  communityDropdownOpen.value = false;
  await switchCommunity(scope);
}

async function switchCommunity(scope: AvailableScope) {
  if (switchingScopeKey.value || scope.community_id === scopeStore.communityId) return;
  switchingScopeKey.value = scopeKeyOf(scope);
  loadVersion += 1;
  try {
    await bindAvailableScope(scope, scopeStore);
    rememberScope(sessionStore.userId, scope);
    resetLedgerWorkspace();
    await loadLedgerOptions();
    await load();
    uni.showToast({ title: `已进入${scope.community_name}`, icon: "none" });
  } catch {
    uni.showToast({ title: "小区切换失败，请重试", icon: "none" });
    await loadLedgerOptions();
    await load();
  } finally {
    switchingScopeKey.value = "";
  }
}

/** 换小区（含「新建小区」后进来）必须丢掉上一个小区缓存的车库：否则会显示别人的车库。 */
watch(
  () => `${scopeStore.tenantId}:${scopeStore.communityId}`,
  (next, previous) => {
    if (!previous || next === previous || switchingScopeKey.value) return;
    resetLedgerWorkspace();
    void loadLedgerOptions().then(() => load());
  },
);

onLoad((queryParams) => {
  if (typeof queryParams?.id === "string") ledgerId.value = queryParams.id;
});
async function initialize() {
  if (initialized && !ledgerId.value) return;
  initialized = true;
  await vip.refresh();
  void loadCommunityContext();
  if (!ledgers.value.length) await loadLedgerOptions();
  await load();
}

/** 下拉刷新必须真拉一次：initialize 的「已初始化」短路会让刷新变成空操作。 */
async function refresh() {
  initialized = true;
  await vip.refresh();
  await Promise.all([loadCommunityContext(), loadLedgerOptions()]);
  // 新建车库后优先选中它，而不是碰巧排在列表第一位的旧车库。
  const pendingLedgerId = ledgerSignal.takePendingLedgerId();
  if (pendingLedgerId && ledgers.value.some((item) => item.id === pendingLedgerId)) {
    ledgerId.value = pendingLedgerId;
  }
  await load();
}

defineExpose({ refresh });

onMounted(() => void initialize());
onShow(() => {
  // 刚在编辑页删过/改过车库：必须绕开 initialize 的「已初始化」短路。
  // 用版本号比较，Tab 和 redirect 打开的车位页各自刷新，不会互相吞掉标记。
  if (ledgerSignal.revision !== handledLedgerRevision) {
    handledLedgerRevision = ledgerSignal.revision;
    void refresh();
    return;
  }
  void initialize();
});

function setFloor(value: string | undefined) {
  filterStore.parkingFloorNo = value;
  const floor = ledger.value?.floors.find((item) => item.floorNo === value);
  filterStore.parkingZoneCode = floor?.zones[0]?.zoneCode;
  closeSelection();
  void loadPublishedMap();
}

function setZone(value: string | undefined) {
  filterStore.parkingZoneCode = value;
  closeSelection();
  void loadPublishedMap();
}

function setStatus(value: ParkingDisplayStatus | null) {
  filterStore.parkingDisplayStatus = value ?? undefined;
  closeSelection();
}

function openLevelPick() {
  levelPickOpen.value = true;
}

function toggleViewMode() {
  viewMode.value = viewMode.value === "map" ? "ledger" : "map";
  uni.showToast({
    title: viewMode.value === "map" ? "已切换到布局图" : "已切换到列表",
    icon: "none",
  });
}

function selectSpace(space: ParkingSpace) {
  if (selectedSpace.value?.id !== space.id) selectionPanelCollapsed.value = false;
  selectedSpace.value = space;
}

async function pickLedger(id: string) {
  if (id === ledgerId.value || loading.value) return;
  ledgerId.value = id;
  filterStore.parkingFloorNo = undefined;
  filterStore.parkingZoneCode = undefined;
  closeSelection();
  await load();
  if (floors.value.length <= 1 && zones.value.length <= 1) levelPickOpen.value = false;
}

function pickFloor(value: string | undefined) {
  setFloor(value);
  const zoneCount = ledger.value?.floors.find((item) => item.floorNo === value)?.zones.length ?? 0;
  if (zoneCount <= 1) levelPickOpen.value = false;
}

function pickZone(value: string | undefined) {
  levelPickOpen.value = false;
  setZone(value);
}

function closeSelection() {
  selectedSpace.value = undefined;
  selectionPanelCollapsed.value = false;
  cancelSelectionPanelDrag();
}

function toggleSelectionPanel() {
  if (ignoreNextGripClick) {
    ignoreNextGripClick = false;
    return;
  }
  selectionPanelCollapsed.value = !selectionPanelCollapsed.value;
}

function readTouchY(event: SelectionPanelTouchEvent, changed = false) {
  const points = changed ? event.changedTouches : event.touches;
  const point = points?.[0];
  return point?.clientY ?? point?.pageY;
}

function startSelectionPanelDrag(event: SelectionPanelTouchEvent) {
  selectionPanelDragStartY = readTouchY(event);
  selectionPanelDragDeltaY = 0;
}

function moveSelectionPanelDrag(event: SelectionPanelTouchEvent) {
  const currentY = readTouchY(event);
  if (selectionPanelDragStartY === undefined || currentY === undefined) return;
  selectionPanelDragDeltaY = currentY - selectionPanelDragStartY;
}

function endSelectionPanelDrag(event: SelectionPanelTouchEvent) {
  const endY = readTouchY(event, true);
  if (selectionPanelDragStartY !== undefined && endY !== undefined) {
    selectionPanelDragDeltaY = endY - selectionPanelDragStartY;
  }

  const wasDirectionalDrag =
    Math.abs(selectionPanelDragDeltaY) >= SELECTION_PANEL_DRAG_THRESHOLD_PX;
  selectionPanelCollapsed.value = resolveSelectionPanelCollapsed(
    selectionPanelCollapsed.value,
    selectionPanelDragDeltaY,
  );
  cancelSelectionPanelDrag();

  if (wasDirectionalDrag) {
    ignoreNextGripClick = true;
    setTimeout(() => {
      ignoreNextGripClick = false;
    }, 350);
  }
}

function cancelSelectionPanelDrag() {
  selectionPanelDragStartY = undefined;
  selectionPanelDragDeltaY = 0;
}

function openSpace(id: string) {
  uni.navigateTo({ url: `/pages/parking-extra/detail/index?id=${encodeURIComponent(id)}` });
}

function editLedger() {
  if (!ledger.value) return;
  if (!vip.can("parking.write")) {
    vip.openBenefits(
      "parking",
      `/pages/parking/layout/index?id=${encodeURIComponent(ledger.value.id)}`,
    );
    return;
  }
  uni.navigateTo({
    url: `/pages/parking-extra/ledger-form/index?id=${encodeURIComponent(ledger.value.id)}`,
  });
}

function createLedger() {
  const url = buildParkingLedgerCreateUrl();
  if (!vip.can("parking.write")) {
    vip.openBenefits("parking", url);
    return;
  }
  uni.navigateTo({ url });
}

function handleSpace() {
  if (!selectedSpace.value) return;
  if (!vip.can("parking.write")) {
    vip.openBenefits(
      "parking",
      `/pages/parking/layout/index?id=${encodeURIComponent(ledgerId.value)}`,
    );
    return;
  }
  uni.navigateTo({
    url: buildParkingSubjectRegistrationUrl(selectedSpace.value.id),
  });
}
</script>

<template>
  <view
    :class="[
      'asset-page',
      'layout-page',
      {
        'layout-page--tab': Boolean(pageTitle),
        'layout-page--selection-open': selectedSpace && !selectionPanelCollapsed,
        'layout-page--selection-collapsed': selectedSpace && selectionPanelCollapsed,
      },
    ]"
    :style="pageTitle ? nativeNavigationStyle : undefined"
  >
    <view v-if="pageTitle" class="page-nav-header">
      <text class="page-nav-header__title">{{ pageTitle }}</text>
    </view>
    <view v-if="scopeStore.hasActiveScope && currentTenantScopes.length" class="community-dropdown">
      <view
        class="community-dropdown__trigger"
        role="button"
        aria-label="切换小区"
        @click="communityDropdownOpen = !communityDropdownOpen"
      >
        <text class="community-dropdown__name">{{ scopeStore.communityName }}</text>
        <AppIcon name="caret-down" tone="muted" :size="14" decorative />
      </view>
      <view v-if="communityDropdownOpen" class="community-dropdown__panel">
        <view
          v-for="scope in currentTenantScopes"
          :key="scope.community_id"
          class="community-dropdown__option"
          :class="{ 'community-dropdown__option--active': scope.community_id === scopeStore.communityId }"
          role="button"
          @click="chooseCommunity(scope)"
        >
          <text class="community-dropdown__option-name">{{ scope.community_name }}</text>
          <text class="community-dropdown__option-meta">{{ scope.community_id === scopeStore.communityId ? "当前" : `${scope.permissions.length} 项权限` }}</text>
        </view>
        <text v-if="communityContextLoading && !currentTenantScopes.length" class="community-dropdown__loading">正在读取可用小区…</text>
      </view>
    </view>
    <view v-if="ledgers.length || vip.can('parking.write')" class="ledger-selector">
      <view
        v-if="ledger"
        class="filter-breadcrumb"
        role="button"
        aria-label="切换车库、楼层或分区"
        hover-class="filter-breadcrumb--pressed"
        :hover-stay-time="0"
        @click="openLevelPick"
      >
        <text class="filter-breadcrumb__seg filter-breadcrumb__seg--ledger">{{ ledger.ledgerName }}</text>
        <template v-if="floors.length">
          <text class="filter-breadcrumb__sep">·</text>
          <text class="filter-breadcrumb__seg">{{ filterStore.parkingFloorNo ?? floors[0] }}</text>
        </template>
        <template v-if="zones.length">
          <text class="filter-breadcrumb__sep">·</text>
          <text class="filter-breadcrumb__seg">{{ filterStore.parkingZoneCode ?? zones[0] }} 分区</text>
        </template>
        <AppIcon class="filter-breadcrumb__caret" name="caret-down" tone="primary" :size="24" decorative />
      </view>
      <button
        class="ledger-selector__create"
        data-testid="create-parking-ledger"
        @click="createLedger"
      >
        <AppIcon name="add" size="sm" tone="primary" /> 新增车库
      </button>
    </view>
    <SummaryStrip v-if="ledger" :items="summaryItems" />
    <view class="asset-search-row">
      <view class="asset-search asset-search--compact"><AppIcon name="magnifying-glass" tone="muted" :size="30" decorative /><input v-model="query" class="asset-search__input" placeholder="在本车库内搜索车位编号" confirm-type="search" /></view>
      <button
        v-if="!isWide"
        class="view-switch"
        :class="{ 'view-switch--map': viewMode === 'map' }"
        :aria-label="viewMode === 'map' ? '切换到列表视图' : '切换到布局图视图'"
        @click="toggleViewMode"
      >
        <AppIcon :name="viewMode === 'map' ? 'ledger' : 'map'" size="md" tone="primary" />
        <text>{{ viewMode === 'map' ? '列表' : '布局图' }}</text>
      </button>
    </view>
    <view class="filter-bar" :class="{ 'filter-bar--map': viewMode === 'map' }">
      <FilterChips
        :model-value="filterStore.parkingDisplayStatus ?? null"
        :options="statusOptions"
        @update:model-value="setStatus"
      />
    </view>

    <view v-if="loading" class="asset-card loading-card">正在加载车位…</view>
    <template v-else-if="isWide && filteredSpaces.length">
      <view class="workspace">
        <view class="workspace__pane workspace__ledger">
          <view class="asset-card grid-card">
            <view class="grid-heading">
              <text>车位列表</text>
              <view class="grid-heading__aside">
                <text>{{ filteredSpaces.length }} 个车位</text>
                <button class="ledger-row__manage" @click="editLedger"><AppIcon name="gear-six" size="sm" tone="primary" />车库管理</button>
              </view>
            </view>
            <ParkingSpaceGrid :spaces="filteredSpaces" :selected-id="selectedSpace?.id" @select="selectSpace" />
          </view>
        </view>
        <view class="workspace__pane workspace__map">
          <view class="map-view">
            <ParkingMapCanvas
              :spaces="filteredSpaces"
              :document="parkingMapDocument"
              :selected-id="selectedSpace?.id"
              @select="selectSpace"
            />
          </view>
        </view>
      </view>
    </template>
    <view v-else-if="viewMode === 'map' && filteredSpaces.length" class="map-view">
      <ParkingMapCanvas
        :spaces="filteredSpaces"
        :document="parkingMapDocument"
        :selected-id="selectedSpace?.id"
        @select="selectSpace"
      />
    </view>
    <view v-else-if="viewMode === 'ledger' && filteredSpaces.length" class="asset-card grid-card">
      <view class="grid-heading">
        <text>车位列表</text>
        <view class="grid-heading__aside">
          <text>{{ filteredSpaces.length }} 个车位</text>
          <button class="ledger-row__manage" @click="editLedger"><AppIcon name="gear-six" size="sm" tone="primary" />车库管理</button>
        </view>
      </view>
      <ParkingSpaceGrid :spaces="filteredSpaces" :selected-id="selectedSpace?.id" @select="selectSpace" />
    </view>
    <PageState
      v-else-if="!loading"
      :icon="emptyState.icon"
      :title="emptyState.title"
      :description="emptyState.description"
      :action-label="emptyState.actionLabel"
      @action="handleEmptyAction"
    />

    <view
      v-if="selectedSpace"
      :class="[
        'selection-panel',
        { 'selection-panel--collapsed': selectionPanelCollapsed },
      ]"
    >
      <button
        class="selection-grip-button"
        hover-class="none"
        :aria-label="selectionPanelCollapsed ? '展开车位详情面板' : '收起车位详情面板'"
        @click.stop="toggleSelectionPanel"
        @touchstart.stop="startSelectionPanelDrag"
        @touchmove.stop.prevent="moveSelectionPanelDrag"
        @touchend.stop="endSelectionPanelDrag"
        @touchcancel.stop="cancelSelectionPanelDrag"
      >
        <view class="selection-grip" />
      </button>
      <view class="selection-head">
        <view>
          <text class="selection-no">{{ selectedSpace.spaceNo }}</text>
          <text class="selection-meta">{{ ledger?.ledgerName }} · {{ selectedSpace.floorNo }} · {{ selectedSpace.zoneCode }} 分区</text>
        </view>
        <view class="selection-head-actions">
          <AssetStatusTag
            :label="PARKING_DISPLAY_LABELS[getParkingDisplayStatus(selectedSpace)]"
            :tone="parkingDisplayTone(getParkingDisplayStatus(selectedSpace))"
          />
          <AppIconButton
            class="selection-close"
            label="关闭车位详情"
            name="close"
            size="sm"
            variant="neutral"
            @click="closeSelection"
          />
        </view>
      </view>
      <view v-if="!selectionPanelCollapsed" class="selection-actions">
        <template v-if="selectedSpaceIsVacant">
          <button class="selection-button selection-button--secondary" @click="openSpace(selectedSpace.id)">查看详情</button>
          <button class="selection-button selection-button--primary" @click="handleSpace">登记使用</button>
        </template>
        <button v-else class="selection-button selection-button--primary" @click="openSpace(selectedSpace.id)">查看详情</button>
      </view>
    </view>

    <view v-if="levelPickOpen" class="level-pick-mask" @click="levelPickOpen = false">
      <view class="level-pick" @click.stop>
        <view class="level-pick__bar" />
        <view class="level-pick__hd">
          <view class="level-pick__title-row">
            <text class="level-pick__title">切换车库 / 楼层 / 分区</text>
          </view>
          <text class="level-pick__cancel" role="button" @click="levelPickOpen = false">取消</text>
        </view>
        <view v-if="ledgers.length > 1" class="level-pick__group">
          <text class="level-pick__group-title">车库</text>
          <view v-for="item in ledgers" :key="item.id" class="level-pick__row" role="button" @click="pickLedger(item.id)">
            <text class="level-pick__row-label" :class="{ 'level-pick__row-label--current': item.id === ledgerId }">{{ item.ledgerName }}</text>
            <AppIcon v-if="item.id === ledgerId" name="check-circle" tone="primary" :size="28" decorative />
          </view>
        </view>
        <view v-if="floors.length > 1" class="level-pick__group">
          <text class="level-pick__group-title">楼层</text>
          <view v-for="item in floorOptions" :key="item.value" class="level-pick__row" role="button" @click="pickFloor(item.value)">
            <text class="level-pick__row-label" :class="{ 'level-pick__row-label--current': item.value === filterStore.parkingFloorNo }">{{ item.label }}</text>
            <AppIcon v-if="item.value === filterStore.parkingFloorNo" name="check-circle" tone="primary" :size="28" decorative />
          </view>
        </view>
        <view v-if="zones.length > 1" class="level-pick__group">
          <text class="level-pick__group-title">分区</text>
          <view v-for="item in zoneOptions" :key="item.value" class="level-pick__row" role="button" @click="pickZone(item.value)">
            <text class="level-pick__row-label" :class="{ 'level-pick__row-label--current': item.value === filterStore.parkingZoneCode }">{{ item.label }}</text>
            <AppIcon v-if="item.value === filterStore.parkingZoneCode" name="check-circle" tone="primary" :size="28" decorative />
          </view>
        </view>
        <text v-if="ledgers.length <= 1 && floors.length <= 1 && zones.length <= 1" class="level-pick__empty">当前车库只有一层一个分区，无需切换</text>
      </view>
    </view>
    <VipLockedOverlay
      v-if="parkingLocked"
      scene="parking"
      :reserve-tab-bar="Boolean(pageTitle)"
      :redirect="`/pages/parking/layout/index?id=${encodeURIComponent(ledgerId)}`"
    />
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.layout-page { padding-bottom: 180rpx; }
.layout-page--tab { padding-top: var(--native-navigation-top, #{$spacing-half}); }
.page-nav-header { display: flex; min-height: var(--native-navigation-height, 88rpx); align-items: center; justify-content: center; }
.page-nav-header__title { overflow: hidden; max-width: 58%; color: $color-text-primary; font-size: 36rpx; font-weight: 780; line-height: 48rpx; text-align: center; text-overflow: ellipsis; white-space: nowrap; }
.layout-page--selection-open { padding-bottom: calc(380rpx + constant(safe-area-inset-bottom)); padding-bottom: calc(380rpx + env(safe-area-inset-bottom)); }
.layout-page--selection-collapsed { padding-bottom: calc(260rpx + constant(safe-area-inset-bottom)); padding-bottom: calc(260rpx + env(safe-area-inset-bottom)); }
.community-dropdown__trigger { display: inline-flex; max-width: 100%; min-height: 56rpx; padding: 4rpx 20rpx; align-items: center; justify-content: center; gap: $spacing-half; color: $color-text-primary; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.community-dropdown__name { max-width: 420rpx; overflow: hidden; font-size: $font-body; font-weight: 750; text-overflow: ellipsis; white-space: nowrap; }
.community-dropdown__panel { display: flex; margin-top: 8rpx; padding: $spacing-half; flex-direction: column; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; box-shadow: 0 16rpx 40rpx -20rpx rgba(31, 35, 41, 0.35); }
.community-dropdown__option { display: flex; min-height: 72rpx; padding: 0 $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-1; border-radius: $radius-sm; }
.community-dropdown__option--active { color: $color-primary-text; background: $color-primary-soft; }
.community-dropdown__option-name { overflow: hidden; color: $color-text-primary; font-size: $font-small; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.community-dropdown__option--active .community-dropdown__option-name { color: $color-primary-text; }
.community-dropdown__option-meta { flex: 0 0 auto; color: $color-text-muted; font-size: 20rpx; }
.community-dropdown__option--active .community-dropdown__option-meta { color: $color-primary-text; font-weight: 700; }
.community-dropdown__loading { color: $color-text-muted; font-size: $font-small; }
.ledger-selector { display: flex; align-items: center; gap: 12rpx; margin-bottom: 12rpx; }
.filter-breadcrumb { position: relative; display: inline-flex; min-width: 0; max-width: 100%; flex: 1 1 auto; overflow: hidden; align-items: center; gap: 8rpx; min-height: $touch-min; padding: 0 20rpx; color: $color-text-primary; background: $color-surface; border: 1rpx solid $color-border-subtle; border-radius: 18rpx; font-size: 25rpx; }
.filter-breadcrumb--pressed { background: #f7f2ee; }
.filter-breadcrumb__seg { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.filter-breadcrumb__seg--ledger { font-weight: 700; }
.filter-breadcrumb__sep { flex: 0 0 auto; color: #a8938a; }
.filter-breadcrumb__caret { flex: 0 0 auto; }
.ledger-selector__create { display: flex; flex: 0 0 auto; align-items: center; justify-content: center; gap: 6rpx; min-height: $touch-min; margin: 0; padding: 0 20rpx; color: $color-primary-text; font-size: 24rpx; font-weight: 800; background: $color-primary-soft; border: 1rpx solid $color-primary-border; border-radius: 18rpx; }
.asset-search--compact { flex: 1 1 auto; min-width: 0; }
.view-switch { display: flex; align-items: center; justify-content: center; gap: 8rpx; flex: 0 0 auto; min-width: 144rpx; min-height: $control-hit-min; margin: 0; padding: 0 12rpx; color: $color-primary-text; font-size: 23rpx; font-weight: 650; white-space: nowrap; background: $color-primary-soft; border: 1rpx solid $color-primary-border; border-radius: $radius-control; }
.view-switch text { white-space: nowrap; }
.view-switch--map { color: #ffffff; background: $color-primary; border-color: $color-primary; }
.filter-bar { position: relative; z-index: 5; margin-bottom: 14rpx; }
.filter-bar--map { position: sticky; top: 0; padding: 8rpx 0; background: $color-warm-background; }
.map-view { position: relative; z-index: 0; margin-top: 4rpx; }
.ledger-row__manage { display: flex; flex: 0 0 auto; align-items: center; justify-content: center; gap: 6rpx; min-height: $touch-min; margin: 0; padding: 0 18rpx; color: $color-primary; font-size: 23rpx; font-weight: 800; background: $color-surface; border: 1rpx solid $color-primary; border-radius: 999rpx; }
.grid-card { padding: 22rpx; }
.grid-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 18rpx; color: $color-text-secondary; font-size: 22rpx; font-weight: 700; }
.grid-heading__aside { display: flex; flex: 0 0 auto; align-items: center; gap: 14rpx; color: $color-text-tertiary; font-size: 22rpx; font-weight: 400; }
.workspace {
  display: grid;
  grid-template-columns: minmax(300px, 36%) minmax(0, 1fr);
  gap: $spacing-2;
  align-items: start;
}
.workspace__pane { min-width: 0; }
.workspace__ledger { max-height: 70vh; overflow-y: auto; }
.loading-card { padding: 50rpx 0; color: $color-text-muted; font-size: 26rpx; text-align: center; }
/* 就地选中的小结卡：贴底，只让开 home indicator。
   小程序里页面区域本来就在 tabBar 之上，再减一次 tabBar 高度会多出一大截空白；
   只有 H5 需要让开 uni-tabbar 的 50px。 */
.selection-panel { position: fixed; z-index: 20; right: 28rpx; bottom: constant(safe-area-inset-bottom); bottom: env(safe-area-inset-bottom); left: 28rpx; padding: 58rpx 24rpx 24rpx; background: $color-surface; border: 1rpx solid $color-border; border-radius: 16rpx; box-shadow: 0 -10rpx 38rpx rgba(16, 24, 40, 0.12); }
/* #ifdef H5 */
.selection-panel { bottom: calc(50px + constant(safe-area-inset-bottom)); bottom: calc(50px + env(safe-area-inset-bottom)); }
/* #endif */
.selection-panel--collapsed { padding-bottom: 20rpx; }
.selection-grip-button { position: absolute; top: -16rpx; left: 50%; z-index: 1; display: flex; align-items: center; justify-content: center; width: 160rpx; height: $control-hit-min; min-height: $control-hit-min; margin: 0; padding: 0; line-height: 1; background: transparent; transform: translateX(-50%); touch-action: none; }
.selection-grip { width: 54rpx; height: 6rpx; background: $color-border-strong; border-radius: 999rpx; }
.selection-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 20rpx; }
.selection-head-actions { display: flex; flex: 0 0 auto; align-items: center; gap: 10rpx; }
.selection-close { flex: 0 0 $control-hit-min; border-radius: 50%; }
.selection-no { display: block; font-size: 31rpx; font-weight: 780; }
.selection-meta { display: block; margin-top: 6rpx; color: $color-text-tertiary; font-size: 21rpx; }
.selection-actions { display: flex; gap: 14rpx; margin-top: 20rpx; }
.selection-button { flex: 1; min-height: $control-hit-min; margin: 0; font-size: 24rpx; font-weight: 700; line-height: $control-hit-min; border-radius: 13rpx; }
.selection-button--secondary { color: $color-primary-text; background: #ffffff; border: 1rpx solid $color-primary-border; }
.selection-button--primary { color: #ffffff; background: $color-primary; }
.level-pick-mask { position: fixed; z-index: 30; inset: 0; background: rgba(53, 27, 22, 0.42); }
.level-pick { position: fixed; z-index: 31; right: 0; bottom: 0; left: 0; padding: 10rpx 32rpx 26rpx; background: $color-surface; border-radius: 40rpx 40rpx 0 0; padding-bottom: calc(26rpx + constant(safe-area-inset-bottom)); padding-bottom: calc(26rpx + env(safe-area-inset-bottom)); }
.level-pick__bar { width: 80rpx; height: 8rpx; margin: 8rpx auto 18rpx; background: #e0d3ca; border-radius: 999rpx; }
.level-pick__hd { display: flex; align-items: center; justify-content: space-between; }
.level-pick__title-row { display: flex; min-width: 0; align-items: center; gap: 12rpx; }
.level-pick__title { color: $color-text-primary; font-size: 30rpx; font-weight: 800; }
.level-pick__cancel { padding: 8rpx 0 8rpx 24rpx; color: $color-text-muted; font-size: 24rpx; }
.level-pick__group { margin-top: 22rpx; }
.level-pick__group-title { display: block; margin-bottom: 2rpx; color: $color-text-tertiary; font-size: 21rpx; font-weight: 700; }
.level-pick__row { display: flex; min-height: 96rpx; align-items: center; justify-content: space-between; gap: 20rpx; }
.level-pick__row-label { overflow: hidden; color: $color-text-primary; font-size: 26rpx; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.level-pick__row-label--current { color: $color-primary-text; font-weight: 800; }
.level-pick__empty { display: block; margin-top: 24rpx; padding-bottom: 12rpx; color: $color-text-tertiary; font-size: 22rpx; text-align: center; }
@media (min-width: 750px) { .selection-panel { right: 50%; left: 50%; width: 694rpx; transform: translateX(-50%); } }
</style>
