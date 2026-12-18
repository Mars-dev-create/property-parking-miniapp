<script setup lang="ts">
import { onLoad, onShareAppMessage, onShow, onUnload } from "@dcloudio/uni-app";
import { computed, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import ClassOptionSheet from "@/components/people/ClassOptionSheet.vue";
import { appConfig } from "@/config/env";
import BuildingCreateSheet from "@/pages/building/components/BuildingCreateSheet.vue";
import CommunityLogoButton from "@/pages/building/components/CommunityLogoButton.vue";
import { useBuildingGenerationStore } from "@/stores/building-generation";
import { useRoomPendingEditsStore } from "@/stores/room-pending-edits";
import RoomCreateSheet from "@/pages/building/components/RoomCreateSheet.vue";
import RoomQuickSheet from "@/pages/building/components/RoomQuickSheet.vue";
import {
  buildingFloorRows as buildBuildingFloorRows,
  readableRequestFailure,
  buildingListFocusAfterSave,
  buildRoomUpdateFromPending,
  customerTypeColor,
  isLivingStatusLight,
  livingStatusColor,
  livingStatusLabel,
  roomGridCustomerType,
  roomGridMarkCodes,
  ROOM_MARK_CODES,
  compareFloorNo,
  roomMarkColor,
  roomMarkHint,
  roomMarkLabel,
  type BuildingFloorRoom,
  type BuildingFloorRow,
} from "@/pages/building/model";
import {
  activeRoomFilterCount,
  applyRoomFilters,
  cloneRoomFilters,
  defaultRoomFilters,
  ROOM_BILLING_OPTIONS,
  ROOM_CUSTOMER_NATURE_OPTIONS,
  ROOM_CUSTOMER_TYPE_OPTIONS,
  ROOM_LIVING_OPTIONS,
  ROOM_OWNER_REGISTRATION_OPTIONS,
  roomFilterLabel,
  roomFilterPickerRange,
  roomFilterValueAt,
  roomFiltersActive,
  type RoomFilterState,
} from "@/pages/building/room-filters";
import {
  getPreviewBuildingList,
  getPreviewRoomGrid,
  shouldUsePreviewData,
} from "@/preview/demo-data";
import {
  deleteBuilding,
  getBuilding,
  listUnitRooms,
  listBuildings,
  updateRoom,
  updateRoomFeatures,
  type BuildingDetail,
  type BuildingListItem,
  type CustomerType,
  type RoomGridItemData,
} from "@/services/buildings";
import { listCommunities, type CommunityListItem } from "@/services/communities";
import {
  getResidentDashboard,
  type ResidentDashboardData,
} from "@/services/resident";
import {
  bindAvailableScope,
  listAvailableScopes,
  type AvailableScope,
} from "@/services/scopes";
import { ensureAuthenticationRestored } from "@/services/auth";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { runtimeTokens } from "@/styles/tokens";
import { getProfile, type ProfileData } from "@/services/profile";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { rememberScope } from "@/services/scope-preferences";

type PageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";
type BuildingAccessState = "checking" | "guest" | "ready";

const scopeStore = useScopeStore();
const generationStore = useBuildingGenerationStore();
const pendingStore = useRoomPendingEditsStore();
let roomsLoadVersion = 0;
let communityContextVersion = 0;
const sessionStore = useSessionStore();
const nativeNavigationStyle = getNativeNavigationStyle();
const accessState = ref<BuildingAccessState>("checking");
const previewMode = computed(() =>
  shouldUsePreviewData({
    developmentPreview: sessionStore.developmentPreview,
    authenticated: sessionStore.isAuthenticated,
    guestBrowseEnabled: appConfig.guestBrowseEnabled,
  }),
);

const status = ref<PageStatus>("loading");
const buildings = ref<BuildingListItem[]>([]);
const selectedBuildingId = ref("");
/** 转发链接带进来的楼栋 ID，楼栋列表加载完成后消费一次。 */
const pendingSharedBuildingId = ref("");
const selectedBuilding = ref<BuildingDetail | null>(null);
const selectedRooms = ref<BuildingFloorRoom[]>([]);
const communityMenuOpen = ref(false);
const buildingDropdownOpen = ref(false);
const unitDropdownOpen = ref(false);
const selectedUnitNo = ref<number | null>(null);
const roomSheetOpen = ref(false);
const roomSheetId = ref("");
const roomSheetRoom = ref<RoomGridItemData | null>(null);
const roomSheetReloadToken = ref(0);
const createSheetOpen = ref(false);
const roomsStatus = ref<"idle" | "loading" | "ready" | "empty" | "error">("idle");
const roomsError = ref("");
const deletingBuilding = ref(false);
const residentDashboard = ref<ResidentDashboardData | null>(null);
const errorMessage = ref("");
const selectedFilter = ref<"all" | "active" | "overdue">("all");
const roomFilters = ref<RoomFilterState>(defaultRoomFilters());
const roomFilterDraft = ref<RoomFilterState>(defaultRoomFilters());
const roomFilterOpen = ref(false);
const roomFilterClassPicker = ref<"nature" | "type" | null>(null);
const statisticsBuildingId = ref("");
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const loadingMore = ref(false);
let loadVersion = 0;
const MAX_RETAINED_BUILDINGS = 200;
const isResident = computed(() => scopeStore.roleCodes.includes("RESIDENT"));
const canManageCommunities = computed(
  () => !isResident.value && scopeStore.hasPermission("community.manage"),
);
const canEditSelectedBuilding = computed(
  () =>
    !previewMode.value &&
    Boolean(selectedBuilding.value) &&
    scopeStore.hasPermission("building.write"),
);
const canDeleteSelectedBuilding = computed(
  () =>
    !previewMode.value &&
    Boolean(selectedBuilding.value) &&
    scopeStore.hasPermission("building.delete"),
);
const canManageBuildingActions = computed(
  () => !previewMode.value && (canEditSelectedBuilding.value || canDeleteSelectedBuilding.value),
);
const canManageContextMenu = computed(
  () => !isResident.value && !previewMode.value && (canManageCommunities.value || canManageBuildingActions.value),
);

const roomCreateOpen = ref(false);

function openRoomCreate() {
  if (!canEditSelectedBuilding.value || !selectedBuilding.value) return;
  roomCreateOpen.value = true;
}

async function refreshAfterRoomMutation() {
  roomCreateOpen.value = false;
  closeRoomSheet();
  if (selectedBuildingId.value) {
    await selectBuilding(selectedBuildingId.value, true);
  }
}
const selectedBuildingName = computed(
  () =>
    selectedBuilding.value?.name ??
    buildings.value.find((item) => item.building_id === selectedBuildingId.value)?.name ??
    "选择楼栋",
);

// 微信右上角转发：标题带当前楼栋名，路径只带楼栋 ID，接收方走自己的登录与权限校验。
onShareAppMessage(() => ({
  title: `${selectedBuildingName.value} · 户号一览`,
  path: selectedBuildingId.value
    ? `/pages/building/index?building=${selectedBuildingId.value}`
    : "/pages/building/index",
}));
const unitOptions = computed<{ unit_no: number; label: string }[]>(() => {
  const units = selectedBuilding.value?.units ?? [];
  if (units.length) {
    return units.map((unit) => ({ unit_no: unit.unit_no, label: unit.name }));
  }
  if (previewMode.value) return [{ unit_no: 1, label: "1单元" }];
  const unitNos = Array.from(
    new Set(
      selectedRooms.value
        .map((room) => room.unit_no)
        .filter((value): value is number => typeof value === "number"),
    ),
  ).sort((left, right) => left - right);
  return unitNos.map((unitNo) => ({ unit_no: unitNo, label: `${unitNo}单元` }));
});
const selectedUnitLabel = computed(
  () => unitOptions.value.find((option) => option.unit_no === selectedUnitNo.value)?.label ?? "选择单元",
);
const unitScopedRooms = computed(() =>
  selectedUnitNo.value === null
    ? selectedRooms.value
    : selectedRooms.value.filter((room) => room.unit_no === selectedUnitNo.value),
);
const availableScopes = ref<AvailableScope[]>([]);
const managedCommunities = ref<CommunityListItem[]>([]);
const currentManagedCommunity = computed(
  () => managedCommunities.value.find((item) => item.community_id === scopeStore.communityId) ?? null,
);
const currentCommunityLogoFileId = computed(
  () => currentManagedCommunity.value?.logo_file_id ?? null,
);
const communityContextLoading = ref(false);
const switchingScopeKey = ref("");
const communityDropdownOpen = ref(false);
const communityOperationError = ref("");
const profile = ref<ProfileData | null>(null);
const currentTenantScopes = computed(() =>
  availableScopes.value.filter((scope) => scope.tenant_id === scopeStore.tenantId),
);
const needsWorkspaceSetup = computed(
  () => accessState.value === "ready" && !isResident.value && !scopeStore.hasActiveScope,
);
const stateTitle = computed(() =>
  status.value === "loading"
    ? isResident.value
      ? "正在核对本人房屋"
      : "正在加载楼栋"
    : status.value === "empty"
      ? isResident.value
        ? "暂无已核验房屋"
        : "还没有楼栋"
      : status.value === "no-permission"
        ? isResident.value
          ? "无权查看本人房屋"
          : "无权查看楼栋"
        : isResident.value
          ? "房屋信息加载失败"
          : "楼栋加载失败",
);
const stateDescription = computed(() => {
  if (needsWorkspaceSetup.value) {
    return scopeStore.tenantId
      ? "先新增小区。进入小区后，再新建楼栋。"
      : "先创建或加入物业组织，再新增小区和楼栋。";
  }
  if (status.value !== "empty") return errorMessage.value;
  if (isResident.value) return "如实际房屋尚未显示，请联系物业核对业主或使用人关系。";
  return scopeStore.hasPermission("building.write")
    ? "创建首栋楼后，系统会按模板生成单元和户号。"
    : "当前小区尚无可查看的楼栋。";
});
const stateActionLabel = computed(() =>
  status.value === "error" ? "重新加载" : "",
);

/** ③ 小区菜单里「小区管理」尾注接真实计数：当前小区的权限数 */
const currentScopePermissionCount = computed(
  () =>
    currentTenantScopes.value.find((scope) => scope.community_id === scopeStore.communityId)
      ?.permissions.length ?? 0,
);
const roomsEmptyText = "当前楼栋暂无户号";
const roomFilterActive = computed(() => roomFiltersActive(roomFilters.value));
const roomFilterActiveCount = computed(() => activeRoomFilterCount(roomFilters.value));
const roomFloorOptions = computed(() =>
  Array.from(new Set(unitScopedRooms.value.map((room) => room.floor_no))).sort(
    compareFloorNo,
  ),
);
const roomLivingPickerRange = roomFilterPickerRange(ROOM_LIVING_OPTIONS);
const roomBillingPickerRange = roomFilterPickerRange(ROOM_BILLING_OPTIONS);
const roomOwnerPickerRange = roomFilterPickerRange(ROOM_OWNER_REGISTRATION_OPTIONS);
const roomFloorPickerRange = computed(() => [
  "全部",
  ...roomFloorOptions.value.map((floor) => `${floor}层`),
]);
const roomLivingFilterLabel = computed(() =>
  roomFilterLabel(roomFilterDraft.value.livingStatus, ROOM_LIVING_OPTIONS),
);
const roomBillingFilterLabel = computed(() =>
  roomFilterLabel(roomFilterDraft.value.billingStatus, ROOM_BILLING_OPTIONS),
);
const roomFloorFilterLabel = computed(() =>
  roomFilterDraft.value.floor === null ? "全部" : `${roomFilterDraft.value.floor}层`,
);
const roomCustomerTypeFilterLabel = computed(() =>
  roomFilterLabel(roomFilterDraft.value.customerType, ROOM_CUSTOMER_TYPE_OPTIONS),
);
const roomCustomerNatureFilterLabel = computed(() =>
  roomFilterLabel(roomFilterDraft.value.customerNature, ROOM_CUSTOMER_NATURE_OPTIONS),
);
const roomOwnerFilterLabel = computed(() =>
  roomFilterLabel(roomFilterDraft.value.ownerRegistration, ROOM_OWNER_REGISTRATION_OPTIONS),
);
const roomFilterClassOptions = computed(() =>
  roomFilterClassPicker.value === "nature"
    ? ROOM_CUSTOMER_NATURE_OPTIONS
    : ROOM_CUSTOMER_TYPE_OPTIONS,
);
const roomFilterClassSelected = computed(() =>
  roomFilterClassPicker.value === "nature"
    ? roomFilterDraft.value.customerNature
    : roomFilterDraft.value.customerType,
);
const filteredRooms = computed(() => applyRoomFilters(unitScopedRooms.value, roomFilters.value));
const buildingFloorRows = computed<BuildingFloorRow[]>(() => {
  const rooms = filteredRooms.value;
  if (!rooms.length) return [];
  const source = unitScopedRooms.value.length ? unitScopedRooms.value : rooms;
  // 楼层可能是 J、3A、夹层，范围只对纯数字楼层求值，避免 NaN。
  const numericFloors = source
    .map((room) => room.floor_no)
    .filter((value) => /^-?\d+$/.test(String(value)))
    .map((value) => Number(value));
  const generation = selectedBuilding.value?.generation ?? {
    start_floor: numericFloors.length ? Math.min(...numericFloors) : 1,
    highest_floor: numericFloors.length ? Math.max(...numericFloors) : 1,
    skipped_floors: [],
    floor_overrides: [],
  };
  // 筛选是在找户号，避难层只是空占位行，筛选态下留着只会把结果撑长。
  return buildBuildingFloorRows(rooms, generation, { includeRefugeRows: !roomFilterActive.value });
});
const roomGridColumns = computed(() => {
  const perFloor = buildingFloorRows.value
    .filter((row): row is Extract<BuildingFloorRow, { kind: "rooms" }> => row.kind === "rooms")
    .map((row) => row.rooms.length);
  // 上限从 4 放开到 8：每层户数多时不再挤成窄条，超出可视宽度后由外层 scroll-view 横向滑动。
  return Math.min(Math.max(1, ...perFloor), 8);
});
const roomMetrics = computed(() => {
  const total = unitScopedRooms.value.length;
  if (!total) return { items: [] as { title: string; rateLabel: string; value: string; numerator: number; denominator: number }[] };
  const occupied = unitScopedRooms.value.filter((room) => room.living_status === "long_stay").length;
  const rented = unitScopedRooms.value.filter((room) => room.living_status === "rented").length;
  const paid = unitScopedRooms.value.filter((room) => room.billing_status === "paid").length;
  const metric = (title: string, rateLabel: string, numerator: number) => ({
    title,
    rateLabel,
    value: ((numerator / total) * 100).toFixed(1),
    numerator,
    denominator: total,
  });
  return {
    items: [
      metric("当前入住", "入住率", occupied),
      metric("物业费收缴", "收缴率", paid),
      metric("空置房源", "空置率", total - occupied - rented),
    ],
  };
});
type RoomCellTone = { background: string; color: string };

function updateRoomFilterDraft(patch: Partial<RoomFilterState>) {
  roomFilterDraft.value = { ...roomFilterDraft.value, ...patch };
}

function openRoomFilter() {
  roomFilterDraft.value = cloneRoomFilters(roomFilters.value);
  roomFilterOpen.value = true;
}

function closeRoomFilter() {
  roomFilterOpen.value = false;
}

function confirmRoomFilter() {
  roomFilters.value = cloneRoomFilters(roomFilterDraft.value);
  roomFilterOpen.value = false;
}

function resetRoomFilterDraft() {
  roomFilterDraft.value = defaultRoomFilters();
}

function clearRoomFilters() {
  roomFilters.value = defaultRoomFilters();
}

function pickerIndex(event: { detail?: { value?: string } }): number {
  const index = Number(event.detail?.value);
  return Number.isFinite(index) && index >= 0 ? index : 0;
}

function onLivingFilterChange(event: { detail?: { value?: string } }) {
  updateRoomFilterDraft({
    livingStatus: roomFilterValueAt(ROOM_LIVING_OPTIONS, pickerIndex(event)),
  });
}

function onBillingFilterChange(event: { detail?: { value?: string } }) {
  updateRoomFilterDraft({
    billingStatus: roomFilterValueAt(ROOM_BILLING_OPTIONS, pickerIndex(event)),
  });
}

function onFloorFilterChange(event: { detail?: { value?: string } }) {
  const index = pickerIndex(event);
  const picked = index > 0 ? roomFloorOptions.value[index - 1] : undefined;
  // roomFloorOptions 里可能是 int（纯数字楼层）或 str，筛选态统一用字符串比较。
  updateRoomFilterDraft({ floor: picked === undefined ? null : String(picked) });
}

function openRoomFilterClassPicker(kind: "nature" | "type") {
  roomFilterClassPicker.value = kind;
}

function selectRoomFilterClass(value: string | number) {
  if (roomFilterClassPicker.value === "nature") {
    updateRoomFilterDraft({ customerNature: value as number });
  } else if (roomFilterClassPicker.value === "type") {
    updateRoomFilterDraft({ customerType: value as CustomerType });
  }
  roomFilterClassPicker.value = null;
}

function onOwnerFilterChange(event: { detail?: { value?: string } }) {
  updateRoomFilterDraft({
    ownerRegistration: roomFilterValueAt(ROOM_OWNER_REGISTRATION_OPTIONS, pickerIndex(event)),
  });
}

function roomCellTone(
  livingStatus: string | null | undefined,
  billingStatus?: string | null,
  isOverdue?: boolean | null,
): RoomCellTone {
  const overdue = typeof isOverdue === "boolean" ? isOverdue : billingStatus === "overdue";
  if (overdue) return { background: "#fdecec", color: "#c9363d" };
  return {
    background: livingStatusColor(livingStatus),
    color: isLivingStatusLight(livingStatus) ? "#57534e" : "#ffffff",
  };
}

function roomCellAlert(room: RoomGridItemData): boolean {
  return typeof room.is_overdue === "boolean" ? room.is_overdue : room.billing_status === "overdue";
}

function cellMarkCodes(room: RoomGridItemData): (typeof ROOM_MARK_CODES)[number][] {
  const pending = pendingStore.get(room.room_id);
  if (pending?.markCodes !== undefined) {
    return ROOM_MARK_CODES.filter((code) => pending.markCodes?.includes(code));
  }
  return roomGridMarkCodes(room);
}

function scopeKey(scope: AvailableScope): string {
  return `${scope.tenant_id}:${scope.community_id}`;
}

function compareBuildingNames(left: BuildingListItem, right: BuildingListItem): number {
  return left.name.localeCompare(right.name, "zh-CN", { numeric: true, sensitivity: "base" });
}

async function loadUserBrand() {
  // 开发预览没有正式会话；请求受保护资料会 401 并触发全局退出。
  if (previewMode.value) {
    profile.value = null;
    return;
  }
  try {
    const result = await getProfile();
    profile.value = result;
  } catch {
    profile.value = null;
  }
}

function clearSelectedBuildingState() {
  roomsLoadVersion += 1;
  selectedBuildingId.value = "";
  selectedBuilding.value = null;
  selectedRooms.value = [];
  selectedUnitNo.value = null;
  roomsStatus.value = "idle";
  roomsError.value = "";
}

function resetBuildingQuery() {
  roomsLoadVersion += 1;
  selectedFilter.value = "all";
  statisticsBuildingId.value = "";
  nextCursor.value = null;
  hasMore.value = false;
  buildings.value = [];
  selectedBuildingId.value = "";
  selectedBuilding.value = null;
  selectedRooms.value = [];
  selectedUnitNo.value = null;
  roomsStatus.value = "idle";
  roomsError.value = "";
}

async function readCommunityContext(): Promise<{
  scopes: AvailableScope[];
  communities: CommunityListItem[];
}> {
  const scopes = await listAvailableScopes();
  const communities = canManageCommunities.value ? await listCommunities() : [];
  return { scopes, communities };
}

async function loadCommunityContext() {
  if (previewMode.value) {
    availableScopes.value = [];
    managedCommunities.value = [];
    communityOperationError.value = "";
    return;
  }
  if (isResident.value || !scopeStore.tenantId) return;
  const requestVersion = ++communityContextVersion;
  communityContextLoading.value = true;
  try {
    let loaded: { scopes: AvailableScope[]; communities: CommunityListItem[] };
    try {
      loaded = await readCommunityContext();
    } catch (error) {
      if (!(error instanceof ApiClientError) || error.code !== "NETWORK_ERROR") throw error;
      loaded = await readCommunityContext();
    }
    if (requestVersion !== communityContextVersion) return;
    availableScopes.value = loaded.scopes;
    managedCommunities.value = loaded.communities;
    communityOperationError.value = "";
  } catch (error) {
    if (requestVersion !== communityContextVersion) return;
    communityOperationError.value = readableRequestFailure(
      error instanceof ApiClientError ? error : null,
      "小区列表暂时没有加载出来，请稍后重试",
    );
  } finally {
    if (requestVersion === communityContextVersion) communityContextLoading.value = false;
  }
}

async function switchCommunity(scope: AvailableScope) {
  if (switchingScopeKey.value || scope.community_id === scopeStore.communityId) return;
  switchingScopeKey.value = scopeKey(scope);
  communityOperationError.value = "";
  loadVersion += 1;
  status.value = "loading";
  resetBuildingQuery();
  try {
    await bindAvailableScope(scope, scopeStore);
    rememberScope(sessionStore.userId, scope);
    await Promise.all([loadCommunityContext(), loadBuildings()]);
    uni.showToast({ title: `已进入${scope.community_name}`, icon: "none" });
  } catch (error) {
    communityOperationError.value = readableRequestFailure(
      error instanceof ApiClientError ? error : null,
      "小区切换失败，请稍后重试",
    );
    await loadBuildings();
  } finally {
    switchingScopeKey.value = "";
  }
}

async function chooseCommunity(scope: AvailableScope) {
  closeContextMenus();
  await switchCommunity(scope);
}

function openCreateCommunity() {
  closeContextMenus();
  uni.navigateTo({ url: "/pages/community-extra/editor/index" });
}

function openOnboarding() {
  uni.navigateTo({ url: "/pages/onboarding/index" });
}

function openEditCommunity(item: CommunityListItem) {
  closeContextMenus();
  uni.navigateTo({
    url: `/pages/community-extra/editor/index?community_id=${encodeURIComponent(item.community_id)}`,
  });
}

function openCommunityManager() {
  closeContextMenus();
  uni.navigateTo({ url: "/pages/community-extra/manager/index" });
}

function closeContextMenus() {
  communityDropdownOpen.value = false;
  buildingDropdownOpen.value = false;
  unitDropdownOpen.value = false;
  communityMenuOpen.value = false;
}

async function selectBuilding(buildingId: string, force = false) {
  if (!force && selectedBuildingId.value === buildingId) return;
  const sameBuilding = selectedBuildingId.value === buildingId;
  if (previewMode.value) {
    selectedBuildingId.value = buildingId;
    selectedBuilding.value = null;
    selectedRooms.value = getPreviewRoomGrid(buildingId).map((room) => ({ ...room, unit_no: 1 }));
    selectedUnitNo.value = 1;
    roomsStatus.value = selectedRooms.value.length ? "ready" : "empty";
    roomsError.value = "";
    return;
  }
  const requestVersion = ++roomsLoadVersion;
  selectedBuildingId.value = buildingId;
  selectedBuilding.value = null;
  selectedRooms.value = [];
  roomsStatus.value = "loading";
  roomsError.value = "";
  try {
    const detail = await getBuilding(buildingId);
    if (requestVersion !== roomsLoadVersion) return;
    selectedBuilding.value = detail;
    if (!detail.units.length) {
      selectedUnitNo.value = null;
      roomsStatus.value = "empty";
      return;
    }
    const includeFeatures = scopeStore.hasPermission("room_feature.read");
    const unitResults = await mapInBatches(detail.units, 4, (unit) =>
      listUnitRooms(unit.unit_id, includeFeatures),
    );
    if (requestVersion !== roomsLoadVersion) return;
    selectedRooms.value = unitResults.flatMap((result, index) => {
      const unit = detail.units[index];
      return result.items.map((item) => ({
        ...item,
        unit_no: unit?.unit_no ?? result.unit_no,
      }));
    });
    const preferredUnit = sameBuilding ? selectedUnitNo.value : null;
    const availableUnits = detail.units.map((unit) => unit.unit_no);
    selectedUnitNo.value =
      preferredUnit !== null && availableUnits.includes(preferredUnit)
        ? preferredUnit
        : (availableUnits[0] ?? null);
    roomsStatus.value = selectedRooms.value.length ? "ready" : "empty";
  } catch (error) {
    if (requestVersion !== roomsLoadVersion) return;
    roomsStatus.value = "error";
    roomsError.value = error instanceof ApiClientError ? error.message : "楼栋户号加载失败，请稍后重试";
  }
}

async function mapInBatches<T, R>(
  items: T[],
  limit: number,
  worker: (item: T) => Promise<R>,
): Promise<R[]> {
  const results = new Array<R>(items.length);
  let cursor = 0;
  async function run(): Promise<void> {
    while (cursor < items.length) {
      const index = cursor;
      cursor += 1;
      const item = items[index];
      if (item === undefined) return;
      results[index] = await worker(item);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, () => run()));
  return results;
}

function chooseBuilding(buildingId: string) {
  buildingDropdownOpen.value = false;
  unitDropdownOpen.value = false;
  if (buildingId === selectedBuildingId.value) return;
  void selectBuilding(buildingId);
}

function toggleBuildingDropdown() {
  buildingDropdownOpen.value = !buildingDropdownOpen.value;
  communityDropdownOpen.value = false;
  unitDropdownOpen.value = false;
  communityMenuOpen.value = false;
}

function toggleCommunityDropdown() {
  communityDropdownOpen.value = !communityDropdownOpen.value;
  buildingDropdownOpen.value = false;
  unitDropdownOpen.value = false;
  communityMenuOpen.value = false;
}

function toggleContextMenu() {
  communityMenuOpen.value = !communityMenuOpen.value;
  communityDropdownOpen.value = false;
  buildingDropdownOpen.value = false;
  unitDropdownOpen.value = false;
}

function toggleUnitDropdown() {
  if (!unitOptions.value.length) return;
  unitDropdownOpen.value = !unitDropdownOpen.value;
  communityDropdownOpen.value = false;
  buildingDropdownOpen.value = false;
  communityMenuOpen.value = false;
}

function chooseUnit(unitNo: number) {
  selectedUnitNo.value = unitNo;
  unitDropdownOpen.value = false;
}

function normalizeName(value: string): string {
  return value.trim().replace(/\s+/g, " ");
}

function openCreatePage() {
  if (previewMode.value) {
    uni.showToast({ title: "功能预览为只读演示", icon: "none" });
    return;
  }
  if (!scopeStore.hasPermission("building.write")) return;
  createSheetOpen.value = true;
}

function closeCreateSheet() {
  createSheetOpen.value = false;
  const saved = generationStore.savedBuilding;
  if (!saved) return;
  generationStore.savedBuilding = null;
  if (saved.scopeKey !== `${scopeStore.tenantId}:${scopeStore.communityId}`) return;
  const focus = buildingListFocusAfterSave(saved.buildingId);
  statisticsBuildingId.value = focus.statisticsBuildingId;
  selectedBuildingId.value = focus.selectedBuildingId;
  selectedFilter.value = focus.selectedFilter;
  void loadBuildings();
}

function openSelectedBuildingDetail() {
  const target = selectedBuilding.value;
  if (!target) return;
  closeContextMenus();
  uni.navigateTo({
    url: `/pages/building-extra/detail/index?building_id=${encodeURIComponent(target.building_id)}`,
    fail() {
      uni.showToast({ title: "楼栋详情打开失败", icon: "none" });
    },
  });
}

async function removeSelectedBuilding() {
  const target = selectedBuilding.value;
  if (!target || deletingBuilding.value) return;
  closeContextMenus();
  const result = await uni.showModal({
    title: "删除楼栋",
    content: "删除后楼栋、单元和户号结构不可恢复。确认继续？",
    confirmText: "确认删除",
    confirmColor: runtimeTokens.colorDanger,
  });
  if (!result.confirm) return;
  deletingBuilding.value = true;
  try {
    await deleteBuilding(target.building_id, { version: target.version });
    uni.showToast({ title: "楼栋已删除", icon: "success" });
    if (statisticsBuildingId.value === target.building_id) {
      statisticsBuildingId.value = "";
    }
    clearSelectedBuildingState();
    await loadBuildings();
  } catch (error) {
    uni.showToast({
      title: error instanceof ApiClientError ? error.message : "楼栋删除失败，请稍后重试",
      icon: "none",
    });
  } finally {
    deletingBuilding.value = false;
  }
}

async function loadBuildings(options: { append?: boolean } = {}) {
  const append = options.append === true;
  if (append && (loadingMore.value || !hasMore.value || !nextCursor.value)) return;
  const requestVersion = ++loadVersion;
  if (append) {
    loadingMore.value = true;
  } else {
    status.value = "loading";
    nextCursor.value = null;
    hasMore.value = false;
  }
  errorMessage.value = "";
  try {
    if (previewMode.value) {
      if (append) return;
      const preview = getPreviewBuildingList();
      buildings.value = preview.items;
      nextCursor.value = preview.next_cursor;
      hasMore.value = preview.has_more;
      residentDashboard.value = null;
      status.value = "ready";
      const target = preview.items[0];
      if (target) void selectBuilding(target.building_id, true);
      return;
    }
    if (isResident.value) {
      const dashboard = await getResidentDashboard();
      if (requestVersion !== loadVersion) return;
      residentDashboard.value = dashboard;
      buildings.value = [];
      status.value = dashboard.rooms.length ? "ready" : "empty";
      return;
    }
    if (!scopeStore.hasActiveScope) {
      buildings.value = [];
      residentDashboard.value = null;
      status.value = "empty";
      clearSelectedBuildingState();
      return;
    }
    const result = await listBuildings({
      ...(append && nextCursor.value ? { cursor: nextCursor.value } : {}),
      page_size: 20,
      ...(selectedFilter.value === "active"
        ? { status: selectedFilter.value }
        : {}),
      ...(selectedFilter.value === "overdue" ? { overdue_only: true } : {}),
      ...(statisticsBuildingId.value
        ? { building_id: statisticsBuildingId.value }
        : {}),
    });
    if (requestVersion !== loadVersion) return;
    buildings.value = (append
      ? [...buildings.value, ...result.items].slice(-MAX_RETAINED_BUILDINGS)
      : result.items
    ).sort(compareBuildingNames);
    nextCursor.value = result.next_cursor;
    hasMore.value = result.has_more;
    residentDashboard.value = null;
    status.value = buildings.value.length ? "ready" : "empty";
    // 转发链接带了 building 参数时优先选中它，选中后清空，避免后续刷新反复覆盖用户手动切换。
    const sharedId = pendingSharedBuildingId.value;
    pendingSharedBuildingId.value = "";
    const target =
      (sharedId ? buildings.value.find((item) => item.building_id === sharedId) : undefined) ??
      buildings.value.find((item) => item.building_id === selectedBuildingId.value) ??
      buildings.value[0];
    if (target) void selectBuilding(target.building_id, !append);
    else {
      clearSelectedBuildingState();
    }
  } catch (error) {
    if (requestVersion !== loadVersion) return;
    if (!append) {
      buildings.value = [];
      // 列表刷新失败时不能继续展示上一轮选中的楼栋详情。
      clearSelectedBuildingState();
    }
    const permissionDenied = error instanceof ApiClientError && error.statusCode === 403;
    if (append) {
      uni.showToast({ title: "下一页加载失败", icon: "none" });
    } else {
      status.value = permissionDenied ? "no-permission" : "error";
      errorMessage.value =
        error instanceof ApiClientError ? error.message : "楼栋数据加载失败，请稍后重试";
    }
  } finally {
    if (requestVersion === loadVersion) loadingMore.value = false;
  }
}

function consumeStatisticsDrilldown() {
  const detail = uni.getStorageSync("statistics-drilldown") as
    | { route?: string; filters?: Record<string, string | number> }
    | "";
  if (!detail || detail.route !== "/pages/building/index") return;
  uni.removeStorageSync("statistics-drilldown");
  const buildingId = detail.filters?.building_id;
  statisticsBuildingId.value = typeof buildingId === "string" ? buildingId : "";
  if (detail.filters?.fee_status === "overdue") selectedFilter.value = "overdue";
}

function openWechatLogin() {
  uni.navigateTo({ url: "/pages/auth/login/index" });
}

function openBuildingRoom(roomId: string) {
  roomSheetId.value = roomId;
  roomSheetRoom.value = selectedRooms.value.find((room) => room.room_id === roomId) ?? null;
  roomSheetOpen.value = true;
}

function closeRoomSheet() {
  roomSheetOpen.value = false;
  roomSheetId.value = "";
  roomSheetRoom.value = null;
}

function refreshOpenRoomGrid() {
  if (selectedBuildingId.value) void selectBuilding(selectedBuildingId.value, true);
}

function handleStateAction() {
  if (isResident.value) {
    void loadBuildings();
    return;
  }
  if (status.value === "empty" && scopeStore.hasPermission("building.write")) {
    openCreatePage();
    return;
  }
  void loadBuildings();
}

async function prepareBuildingPage() {
  accessState.value = "checking";
  // 游客浏览开关让 previewMode 在未登录时就为 true，若用 previewMode 判断跳过恢复，
  // 已登录用户冷启动会被误判成游客并落到演示数据，所以这里只认「已进入演示态」。
  if (!sessionStore.developmentPreview) {
    await ensureAuthenticationRestored(sessionStore, scopeStore);
  }
  // 游客浏览：未登录但允许游客体验时，自动进入演示态，让用户先看到功能。
  // 注意 previewMode 已因 guestBrowseEnabled 变为 true，这里必须独立判断，否则永远不会打上游客标记。
  if (!sessionStore.isAuthenticated && appConfig.guestBrowseEnabled) {
    sessionStore.enableGuestBrowse();
    if (!scopeStore.hasActiveScope) {
      scopeStore.setScope(
        "00000000-0000-4000-8000-000000000001",
        "00000000-0000-4000-8000-000000000002",
        {
          tenantName: "功能预览物业",
          communityName: "演示小区",
          businessTimezone: "Asia/Shanghai",
          businessDate: new Date().toISOString().slice(0, 10),
          businessYear: new Date().getFullYear(),
          roleCodes: ["OWNER"],
          permissions: [
            "building.read",
            "building.write",
            "building.delete",
            "room_feature.read",
            "room_feature.write",
            "room_feature.statistics",
            "parking.read",
            "parking.write",
            "parking.delete",
            "shop.read",
            "shop.write",
            "shop.delete",
            "statistics.read",
            "export.execute",
            "utility_fee.write",
            "member.manage",
            "property_fee.record",
            "shop_fee.record",
          ],
        },
      );
    }
  }
  if (!sessionStore.isAuthenticated && !previewMode.value) {
    buildings.value = [];
    residentDashboard.value = null;
    status.value = "empty";
    accessState.value = "guest";
    return;
  }
  accessState.value = "ready";
  void loadUserBrand();
  if (previewMode.value) {
    void Promise.all([loadCommunityContext(), loadBuildings()]);
    return;
  }
  if (!isResident.value) consumeStatisticsDrilldown();
  const saved = generationStore.savedBuilding;
  if (saved) {
    generationStore.savedBuilding = null;
    if (saved.scopeKey === `${scopeStore.tenantId}:${scopeStore.communityId}`) {
      const focus = buildingListFocusAfterSave(saved.buildingId);
      statisticsBuildingId.value = focus.statisticsBuildingId;
      selectedBuildingId.value = focus.selectedBuildingId;
      selectedFilter.value = focus.selectedFilter;
    }
  }
  void Promise.all([loadCommunityContext(), loadBuildings()]);
}

/** 下拉刷新与 onShow 共用一条重载路径，两边口径不会漂。 */
function reloadBuildingPage(): Promise<void> {
  if (roomSheetOpen.value) {
    roomSheetReloadToken.value += 1;
    if (selectedBuildingId.value) void selectBuilding(selectedBuildingId.value, true);
  }
  return prepareBuildingPage();
}

usePullDownRefresh(reloadBuildingPage);

onShow(() => {
  void reloadBuildingPage();
});

onLoad((options) => {
  statisticsBuildingId.value = typeof options?.building_id === "string" ? options.building_id : "";
  if (options?.fee_status === "overdue") selectedFilter.value = "overdue";
  // 转发链接会带 building=<id>：记下来，等楼栋列表加载完成后优先选中它。
  pendingSharedBuildingId.value =
    typeof options?.building === "string" ? options.building : "";
});

onUnload(() => {
  loadVersion += 1;
  roomsLoadVersion += 1;
  unlockPageScroll();
});

let previousHtmlOverflow = "";
let previousBodyOverflow = "";
let pageScrollLocked = false;

function lockPageScroll() {
  if (typeof document === "undefined" || pageScrollLocked) return;
  previousHtmlOverflow = document.documentElement.style.overflow;
  previousBodyOverflow = document.body.style.overflow;
  document.documentElement.style.overflow = "hidden";
  document.body.style.overflow = "hidden";
  pageScrollLocked = true;
}

function unlockPageScroll() {
  if (typeof document === "undefined" || !pageScrollLocked) return;
  document.documentElement.style.overflow = previousHtmlOverflow;
  document.body.style.overflow = previousBodyOverflow;
  pageScrollLocked = false;
}

watch(roomSheetOpen, (open) => {
  if (open) lockPageScroll();
  else unlockPageScroll();
});
</script>

<template>
  <page-meta :disable-scroll="roomSheetOpen" />
  <view class="building-page" :class="{ 'building-page--sheet-lock': roomSheetOpen }" :style="nativeNavigationStyle">
  <AppPage
    v-if="accessState === 'checking'"
    warm
    state="loading"
    state-title="正在准备楼栋工作台"
    state-description="正在确认本机登录状态。"
    :show-scope-switcher="false"
    :show-scope-context="false"
  />

  <AppPage
    v-else-if="accessState === 'guest'"
    warm
    :show-scope-switcher="false"
    :show-scope-context="false"
  >
    <template #header>
      <view class="brand-header" data-testid="guest-building-header">
        <view class="brand-header__mark">
          <AppIcon name="buildings" tone="danger" :size="30" decorative />
        </view>
        <view class="brand-header__copy">
          <text class="brand-header__name">小区管家</text>
        </view>
      </view>
    </template>

    <view class="building-guest" data-testid="building-guest">
      <view class="building-guest__mark" aria-hidden="true">
        <AppIcon name="buildings" tone="danger" :size="44" decorative />
      </view>
      <text class="building-guest__title">暂无楼栋数据</text>
      <AppButton class="building-guest__action" @click="openWechatLogin">
        微信一键登录
      </AppButton>
    </view>
  </AppPage>

  <AppPage
    v-else
    class="building-app"
    :class="{ 'building-app--pinned': !isResident }"
    warm
    :title="isResident ? '我的房屋' : ''"
    :description="isResident ? '仅展示本人当前已核验的房屋关系。' : ''"
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="isResident && status !== 'ready' ? status : null"
    :state-title="stateTitle"
    :state-description="stateDescription"
    :state-action-label="stateActionLabel"
    @state-action="handleStateAction"
  >
    <template v-if="isResident" #header>
      <view class="brand-header brand-header--workspace" data-testid="user-brand-header">
        <view class="brand-header__mark">
          <CommunityLogoButton :community-id="scopeStore.communityId" :logo-file-id="currentCommunityLogoFileId" :editable="canManageCommunities" />
        </view>
        <view class="brand-header__workspace-copy">
          <text class="brand-header__workspace-name">{{ scopeStore.displayCommunityName }}</text>
        </view>
      </view>
    </template>

    <template v-if="isResident && residentDashboard">
      <view class="resident-house-summary" data-testid="resident-house-summary">
        <view>
          <text class="resident-house-summary__label">已核验房屋</text>
          <text class="resident-house-summary__value">{{ residentDashboard.rooms.length }}</text>
        </view>
        <view>
          <text class="resident-house-summary__label">关联身份</text>
          <text class="resident-house-summary__name">{{ residentDashboard.subject_name }}</text>
        </view>
      </view>

      <AppNotice
        class="resident-house-notice"
        tone="info"
        title="房屋关系只读"
        :description="residentDashboard.relationship_notice"
      />

      <view class="resident-house-section">
        <view class="resident-house-section__heading">
          <text class="resident-house-section__title">房屋清单</text>
          <text class="resident-house-section__count">{{ residentDashboard.rooms.length }} 户</text>
        </view>
        <view class="resident-house-list" data-testid="resident-house-list">
          <view
            v-for="room in residentDashboard.rooms"
            :key="room.room_id"
            class="resident-house-row"
          >
            <view class="resident-house-row__copy">
              <text class="resident-house-row__title">
                {{ room.building_name }} {{ room.unit_name }} {{ room.display_name }}
              </text>
              <text class="resident-house-row__meta">
                {{ room.area_sqm ? `${room.area_sqm}㎡ · ` : "" }}{{ livingStatusLabel(room.living_status) }}
              </text>
            </view>
            <view class="resident-house-row__aside">
              <text class="resident-house-row__state">已核验</text>
              <text class="resident-house-row__relation">
                {{ room.relation_type === "primary_owner" ? "主业主" : room.relation_type === "co_owner" ? "共有业主" : room.relation_type === "tenant" ? "承租人" : "关联人" }}
              </text>
            </view>
          </view>
        </view>
      </view>
    </template>

    <template v-else>
    <view class="community-workbench" :class="{ 'community-workbench--ready': !needsWorkspaceSetup }" data-testid="community-workbench">
    <view class="building-sticky">
      <view class="brand-header brand-header--workspace" data-testid="user-brand-header">
        <view class="brand-header__mark">
          <CommunityLogoButton :community-id="scopeStore.communityId" :logo-file-id="currentCommunityLogoFileId" :editable="canManageCommunities" />
        </view>
        <view class="brand-header__workspace-copy">
          <text class="brand-header__workspace-name">{{ needsWorkspaceSetup ? (scopeStore.tenantId ? "先新增小区" : "先创建物业") : (scopeStore.tenantName || scopeStore.displayCommunityName) }}</text>
        </view>
      </view>
      <view v-if="needsWorkspaceSetup" class="community-workbench__heading">
        <view class="community-workbench__identity">
          <text class="community-workbench__eyebrow">{{ scopeStore.tenantName || "首次设置" }}</text>
          <text class="community-workbench__title">{{ scopeStore.tenantId ? "先新增小区" : "先创建物业" }}</text>
        </view>
      </view>

      <view v-else-if="scopeStore.hasActiveScope" class="building-context">
        <view class="context-row context-row--primary">
          <view v-if="currentTenantScopes.length" class="community-dropdown community-dropdown--inline">
            <view
              class="community-dropdown__trigger"
              role="button"
              aria-label="切换小区"
              @click="toggleCommunityDropdown"
            >
              <text class="community-dropdown__name">{{ scopeStore.displayCommunityName }}</text>
              <AppIcon name="caret-down" tone="muted" :size="28" decorative />
            </view>
            <view v-if="communityDropdownOpen" class="community-dropdown__panel community-dropdown__panel--inline">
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
            </view>
          </view>
          <text v-else class="context-row__name">{{ scopeStore.displayCommunityName }}</text>
          <view v-if="canManageContextMenu" class="community-menu">
            <view
              class="community-menu__trigger"
              :class="{ 'community-menu__trigger--open': communityMenuOpen }"
              role="button"
              aria-label="管理当前楼栋与小区"
              :aria-expanded="communityMenuOpen"
              data-testid="open-community-menu"
              @click="toggleContextMenu"
            >
              <AppIcon name="gear-six" tone="secondary" :size="36" decorative />
            </view>
            <view v-if="communityMenuOpen" class="community-menu__panel">
              <template v-if="canManageBuildingActions">
                <text class="community-menu__group">当前楼栋</text>
                <button
                  v-if="canEditSelectedBuilding"
                  class="community-menu__item"
                  data-testid="open-building-detail"
                  @click="openSelectedBuildingDetail"
                ><text class="community-menu__ic" aria-hidden="true">✎</text><text class="community-menu__label">修改楼栋</text></button>
                <button
                  v-if="canDeleteSelectedBuilding"
                  class="community-menu__item"
                  data-testid="delete-selected-building"
                  @click="removeSelectedBuilding"
                ><text class="community-menu__ic" aria-hidden="true">🗑︎</text><text class="community-menu__label">删除楼栋</text></button>
              </template>
              <template v-if="canManageCommunities">
                <text class="community-menu__group">小区</text>
                <button
                  class="community-menu__item community-menu__item--hero"
                  data-testid="open-community-create"
                  @click="openCreateCommunity"
                ><text class="community-menu__ic" aria-hidden="true">＋</text><text class="community-menu__label">新增小区</text></button>
                <button
                  class="community-menu__item"
                  data-testid="open-community-edit"
                  :disabled="!currentManagedCommunity"
                  @click="currentManagedCommunity && openEditCommunity(currentManagedCommunity)"
                ><text class="community-menu__ic" aria-hidden="true">✎</text><text class="community-menu__label">编辑小区</text><text v-if="currentManagedCommunity" class="community-menu__tail">当前</text></button>
                <button
                  class="community-menu__item"
                  data-testid="open-community-manager"
                  aria-label="小区管理"
                  @click="openCommunityManager"
                ><text class="community-menu__ic" aria-hidden="true">⚙</text><text class="community-menu__label">小区管理</text><text v-if="currentScopePermissionCount" class="community-menu__tail">{{ currentScopePermissionCount }} 项权限</text></button>
              </template>
            </view>
          </view>
        </view>
        <view class="context-row context-row--selectors">
          <view class="context-select">
            <view
              class="context-select__trigger"
              role="button"
              aria-label="切换楼栋"
              :aria-expanded="buildingDropdownOpen"
              data-testid="open-building-menu"
              @click="toggleBuildingDropdown"
            >
              <text class="context-select__label">{{ selectedBuildingName }}</text>
              <AppIcon name="caret-down" tone="muted" :size="26" decorative />
            </view>
            <view v-if="buildingDropdownOpen" class="context-select__panel">
              <view
                v-for="building in buildings"
                :key="building.building_id"
                class="context-select__option"
                :class="{ 'context-select__option--active': building.building_id === selectedBuildingId }"
                role="button"
                @click="chooseBuilding(building.building_id)"
              >
                <text class="context-select__option-label">{{ building.name }}</text>
                <AppIcon v-if="building.building_id === selectedBuildingId" name="check-circle" tone="primary" :size="26" decorative />
              </view>
              <button
                v-if="hasMore"
                class="context-select__more"
                :disabled="loadingMore"
                @click.stop="loadBuildings({ append: true })"
              >{{ loadingMore ? "加载中…" : "加载更多楼栋" }}</button>
            </view>
          </view>
          <view v-if="unitOptions.length" class="context-select">
            <view
              class="context-select__trigger"
              role="button"
              aria-label="切换单元"
              :aria-expanded="unitDropdownOpen"
              data-testid="open-unit-menu"
              @click="toggleUnitDropdown"
            >
              <text class="context-select__label">{{ selectedUnitLabel }}</text>
              <AppIcon name="caret-down" tone="muted" :size="26" decorative />
            </view>
            <view v-if="unitDropdownOpen" class="context-select__panel">
              <view
                v-for="unit in unitOptions"
                :key="unit.unit_no"
                class="context-select__option"
                :class="{ 'context-select__option--active': unit.unit_no === selectedUnitNo }"
                role="button"
                @click="chooseUnit(unit.unit_no)"
              >
                <text class="context-select__option-label">{{ unit.label }}</text>
                <AppIcon v-if="unit.unit_no === selectedUnitNo" name="check-circle" tone="primary" :size="26" decorative />
              </view>
            </view>
          </view>
          <button
            v-if="scopeStore.hasPermission('building.write')"
            class="building-chip building-chip--add"
            data-testid="open-building-create"
            @click="openCreatePage"
          ><text class="building-chip__plus">＋</text><text class="building-chip__add-label">新增</text></button>
        </view>
        <text v-if="communityContextLoading && !currentTenantScopes.length" class="community-dropdown__loading">正在读取可用小区…</text>
      <view v-if="status === 'ready' && roomsStatus === 'ready' && roomMetrics.items.length" class="building-summary">
        <view v-for="item in roomMetrics.items" :key="item.title" class="building-summary__item">
          <view class="building-summary__head">
            <text class="building-summary__label">{{ item.title }}</text>
            <text class="building-summary__percent" :class="{ 'building-summary__percent--zero': Number(item.value) === 0 }">
              {{ item.value }}%
            </text>
          </view>
          <view class="building-summary__meta">
            <text class="building-summary__count">{{ item.numerator }}/{{ item.denominator }}户</text>
            <text class="building-summary__rate">{{ item.rateLabel }}</text>
          </view>
          <view class="building-summary__track" aria-hidden="true">
            <view class="building-summary__track-fill" :style="{ width: `${Math.min(Number(item.value) || 0, 100)}%` }" />
          </view>
        </view>
      </view>
      <view v-else-if="status === 'ready' && roomsStatus === 'ready'" class="building-summary">
        <view v-for="label in ['当前入住', '物业费收缴', '空置房源']" :key="label" class="building-summary__item">
          <view class="building-summary__head">
            <text class="building-summary__label">{{ label }}</text>
          </view>
          <view class="building-summary__meta">
            <text class="building-summary__count building-summary__count--empty">—</text>
          </view>
          <view class="building-summary__track" aria-hidden="true" />
        </view>
      </view>
      <!-- 筛选房源与新增户号同一排，各占一半；无新增权限时筛选自动占满整行 -->
      <view
        v-if="status === 'ready' && roomsStatus === 'ready'"
        class="room-actions-row"
        :class="{ 'room-actions-row--single': !canEditSelectedBuilding }"
      >
        <view
          class="room-filter-bar"
          data-testid="room-filter-entry"
          role="button"
          aria-label="筛选房源"
          @click="openRoomFilter"
        >
          <text class="room-filter-bar__icon" aria-hidden="true">⌄</text>
          <text class="room-filter-bar__label">筛选房源</text>
          <text v-if="roomFilterActiveCount" class="room-filter-bar__count">{{ roomFilterActiveCount }}</text>
        </view>
        <view
          v-if="canEditSelectedBuilding"
          class="room-add-entry"
          role="button"
          data-testid="room-add-entry"
          @click="openRoomCreate"
        >
          <text class="room-add-entry__plus" aria-hidden="true">＋</text>
          <text class="room-add-entry__label">新增户号</text>
        </view>
      </view>
      <view v-if="roomFilterActive" class="room-filter-result" data-testid="room-filter-result">
        <text class="room-filter-result__text">筛选出 {{ filteredRooms.length }} 户</text>
        <text class="room-filter-result__clear" role="button" aria-label="清除筛选" @click="clearRoomFilters">清除筛选</text>
      </view>
    </view>
    </view>

    <view v-if="needsWorkspaceSetup" class="workspace-empty" data-testid="workspace-community-first">
      <template v-if="!scopeStore.tenantId">
        <text class="workspace-empty__title">先创建物业组织</text>
        <text class="workspace-empty__text">创建或加入物业后，再新增小区和楼栋。</text>
        <AppButton v-if="!previewMode" @click="openOnboarding">去创建</AppButton>
      </template>
      <template v-else>
        <text class="workspace-empty__title">先新增小区</text>
        <text class="workspace-empty__text">小区建好后，再在这个小区里新建楼栋。楼栋不会和小区写在同一张表里。</text>
        <AppButton v-if="canManageCommunities && !previewMode" @click="openCreateCommunity">新增小区</AppButton>
        <text v-else class="workspace-empty__text">当前账号还没有可用小区，请联系管理员分配。</text>
      </template>
    </view>

    <template v-else>

    <AppNotice
      v-if="previewMode"
      class="preview-notice"
      tone="info"
      title="功能预览"
      description="当前展示本地演示数据，仅支持浏览，不会创建或修改真实业务数据。"
    />

    <AppNotice
      v-if="communityOperationError"
      class="community-operation-notice"
      tone="error"
      title="小区操作未完成"
      :description="communityOperationError"
    />

    <BuildingCreateSheet v-if="createSheetOpen" @close="closeCreateSheet" />
    <AppStatePanel
      v-if="status !== 'ready' && !(status === 'empty' && scopeStore.hasPermission('building.write'))"
      class="building-inline-state"
      :kind="status"
      :title="stateTitle"
      :description="stateDescription"
      :action-label="stateActionLabel"
      :icon-name="status === 'empty' ? 'buildings' : undefined"
      :icon-tone="status === 'empty' ? 'danger' : undefined"
      @action="handleStateAction"
    />
    <view
      v-if="status === 'empty' && scopeStore.hasPermission('building.write') && buildings.length === 0"
      class="building-empty-hint"
      data-testid="building-empty-hint"
    >
      <text class="building-empty-hint__title">当前小区还没有楼栋</text>
      <text class="building-empty-hint__description">点上方「+ 新增楼栋」创建第一栋楼，系统会按模板生成单元和户号。</text>
    </view>

    <template v-else-if="status === 'ready'">

    <view v-if="roomsStatus === 'loading'" class="outer-rooms-state">正在加载户号…</view>
    <AppStatePanel v-else-if="roomsStatus === 'error'" kind="error" title="户号加载失败" :description="roomsError" action-label="重新加载户号" @action="selectBuilding(selectedBuildingId, true)" />
    <view v-else-if="roomsStatus === 'empty'" class="outer-rooms-state">{{ roomsEmptyText }}</view>
    <view v-else-if="roomsStatus === 'ready' && !unitScopedRooms.length" class="outer-rooms-state" data-testid="room-unit-empty">当前单元暂无户号</view>
    <view v-else-if="roomsStatus === 'ready' && !buildingFloorRows.length" class="outer-rooms-state" data-testid="room-filter-empty">当前筛选没有匹配的房源</view>
    <view v-else-if="roomsStatus === 'ready'" class="outer-room-grid">
      <template v-for="row in buildingFloorRows" :key="row.kind === 'refuge' ? `refuge-${row.floorNo}` : `floor-${row.floorNo}`">
        <view v-if="row.kind === 'refuge'" class="floor-refuge-row">
          <text class="outer-room-grid__floor floor-refuge-row__floor">{{ row.floorNo }}层</text>
          <view class="floor-refuge-row__bar">
            <text class="floor-refuge-row__label">避难层</text>
          </view>
        </view>
        <view v-else class="outer-room-grid__row">
          <text class="outer-room-grid__floor">{{ row.floorNo }}层</text>
        <scroll-view scroll-x class="outer-room-grid__scroll" :show-scrollbar="false">
        <view class="outer-room-grid__rooms" :style="{ gridTemplateColumns: `repeat(${roomGridColumns}, minmax(140rpx, 1fr))` }">
          <view
            v-for="room in row.rooms"
            :key="room.room_id"
            class="outer-room-cell"
            :class="{
              'outer-room-cell--alert': roomCellAlert(room),
              'outer-room-cell--typed': Boolean(roomGridCustomerType(room)),
            }"
            :style="{
              background: roomCellTone(room.living_status, room.billing_status, room.is_overdue).background,
              color: roomCellTone(room.living_status, room.billing_status, room.is_overdue).color,
            }"
            role="button"
            :aria-label="`${room.display_name} ${room.floor_no}层 ${livingStatusLabel(room.living_status)}`"
            hover-class="outer-room-cell--pressed"
            @click="openBuildingRoom(room.room_id)"
          >
            <text class="outer-room-cell__number">{{ room.display_name }}</text>
            <text class="outer-room-cell__floor-no">{{ room.floor_no }}层</text>
            <text
              v-if="room.living_status"
              class="outer-room-cell__status"
            >{{ livingStatusLabel(room.living_status) }}</text>
            <view
              v-if="roomGridCustomerType(room)"
              class="outer-room-cell__type"
              :style="{ color: customerTypeColor(roomGridCustomerType(room)) ?? undefined }"
              :aria-label="`客户类型${roomGridCustomerType(room)}`"
            >
              <text :style="{ color: customerTypeColor(roomGridCustomerType(room)) ?? undefined }">{{ roomGridCustomerType(room) }}</text>
            </view>
            <view v-if="cellMarkCodes(room).length" class="outer-room-cell__marks">
              <view
                v-for="code in cellMarkCodes(room)"
                :key="code"
                class="outer-room-cell__mark"
                :style="{ background: roomMarkColor(code) }"
                :aria-label="roomMarkLabel(code)"
              >
                <text class="outer-room-cell__mark-glyph">{{ roomMarkHint(code) }}</text>
              </view>
            </view>
          </view>
        </view>
        </scroll-view>
      </view>
    </template>
    </view>

    <view v-if="hasMore" class="building-load-more">
      <AppButton variant="secondary" :loading="loadingMore" @click="loadBuildings({ append: true })">
        加载更多楼栋
      </AppButton>
    </view>

    <RoomQuickSheet
      v-if="roomSheetOpen"
      :room-id="roomSheetId"
      :editable="scopeStore.hasPermission('building.write')"
      :fee-editable="scopeStore.hasPermission('property_fee.record')"
      :utility-editable="scopeStore.hasPermission('utility_fee.write')"
      :reload-token="roomSheetReloadToken"
      @close="closeRoomSheet"
      @classified="refreshOpenRoomGrid"
      @deleted="refreshAfterRoomMutation"
    />
    <RoomCreateSheet
      :open="roomCreateOpen"
      :units="selectedBuilding?.units ?? []"
      :default-unit-no="selectedUnitNo"
      :building-version="selectedBuilding?.version ?? 1"
      @close="roomCreateOpen = false"
      @created="refreshAfterRoomMutation"
    />
    </template>
    </template>
    </view>
    </template>
  </AppPage>

    <view
      v-if="roomFilterOpen"
      class="room-filter-sheet"
      data-testid="room-filter-sheet"
      role="dialog"
      aria-modal="true"
      aria-label="筛选条件"
    >
      <view class="room-filter-sheet__backdrop" @tap="closeRoomFilter" />
      <view class="room-filter-sheet__panel">
        <view class="room-filter-sheet__header">
          <text class="room-filter-sheet__title">筛选条件</text>
          <text
            class="room-filter-sheet__close"
            role="button"
            aria-label="关闭筛选"
            @tap="closeRoomFilter"
          >×</text>
        </view>
        <view class="room-filter-sheet__body">
      <view class="room-filter-field">
        <text class="room-filter-field__label">居住状态</text>
        <picker class="room-filter-field__control" mode="selector" :range="roomLivingPickerRange" @change="onLivingFilterChange">
          <view class="room-filter-field__value" data-testid="room-filter-living">
            <text class="room-filter-field__text">{{ roomLivingFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </picker>
      </view>
      <view class="room-filter-field">
        <text class="room-filter-field__label">缴费状态</text>
        <picker class="room-filter-field__control" mode="selector" :range="roomBillingPickerRange" @change="onBillingFilterChange">
          <view class="room-filter-field__value" data-testid="room-filter-billing">
            <text class="room-filter-field__text">{{ roomBillingFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </picker>
      </view>
      <view class="room-filter-field">
        <text class="room-filter-field__label">楼层</text>
        <picker class="room-filter-field__control" mode="selector" :range="roomFloorPickerRange" @change="onFloorFilterChange">
          <view class="room-filter-field__value" data-testid="room-filter-floor">
            <text class="room-filter-field__text">{{ roomFloorFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </picker>
      </view>
      <view class="room-filter-field">
        <text class="room-filter-field__label">客户类型</text>
        <view class="room-filter-field__control" role="button" @click="openRoomFilterClassPicker('type')">
          <view class="room-filter-field__value" data-testid="room-filter-customer-type">
            <text class="room-filter-field__text">{{ roomCustomerTypeFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </view>
      </view>
      <view class="room-filter-field">
        <text class="room-filter-field__label">客户性质</text>
        <view class="room-filter-field__control" role="button" @click="openRoomFilterClassPicker('nature')">
          <view class="room-filter-field__value" data-testid="room-filter-customer-nature">
            <text class="room-filter-field__text">{{ roomCustomerNatureFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </view>
      </view>
      <view class="room-filter-field">
        <text class="room-filter-field__label">业主登记</text>
        <picker class="room-filter-field__control" mode="selector" :range="roomOwnerPickerRange" @change="onOwnerFilterChange">
          <view class="room-filter-field__value" data-testid="room-filter-owner">
            <text class="room-filter-field__text">{{ roomOwnerFilterLabel }}</text>
            <text class="room-filter-field__chevron" aria-hidden="true">⌄</text>
          </view>
        </picker>
      </view>
        </view>
        <view class="room-filter-sheet__actions">
          <text
            class="room-filter-sheet__reset"
            data-testid="room-filter-reset"
            role="button"
            @tap="resetRoomFilterDraft"
          >重置</text>
          <text
            class="room-filter-sheet__confirm"
            data-testid="room-filter-confirm"
            role="button"
            @tap="confirmRoomFilter"
          >确定筛选</text>
        </view>
      </view>
      <ClassOptionSheet
        v-if="roomFilterClassPicker"
        :title="roomFilterClassPicker === 'nature' ? '选择客户性质' : '选择客户类型'"
        :mark="roomFilterClassPicker === 'type' ? 'badge' : 'dot'"
        :options="roomFilterClassOptions"
        :selected="roomFilterClassSelected"
        @select="selectRoomFilterClass"
        @close="roomFilterClassPicker = null"
      />
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.building-selector__item { display: flex; align-items: center; flex-shrink: 0; }

.building-page--sheet-lock {
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}

.building-page :deep(.app-page) {
  padding-top: var(--native-navigation-top, #{$spacing-half});
  background: $color-background;
}

/* 固定类在 app-page 组件外壳上，不会落到内层 .app-page。
   从外壳再选内层，避免页面和吸顶标题各让出一次胶囊高度。 */
.building-page :deep(.building-app--pinned .app-page),
.building-page :deep(.app-page.building-app--pinned) {
  padding-top: 0;
}

.building-guest {
  display: flex;
  min-height: calc(100vh - 280rpx);
  min-height: calc(100dvh - 280rpx);
  padding: $spacing-6 0 calc($spacing-6 + constant(safe-area-inset-bottom));
  padding: $spacing-6 0 calc($spacing-6 + env(safe-area-inset-bottom));
  align-items: center;
  flex-direction: column;
  justify-content: center;
  text-align: center;
}

.building-guest__mark {
  display: grid;
  width: 144rpx;
  height: 144rpx;
  place-items: center;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-card;
}

.building-guest__title {
  margin-top: $spacing-3;
  color: #1f2329;
  font-size: $font-title;
  font-weight: 760;
  line-height: 56rpx;
}

.building-guest__action {
  width: min(100%, 580rpx);
  margin-top: $spacing-4;
}

:deep(.building-guest__action .app-button--primary) {
  color: $color-text-inverse;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}

:deep(.building-guest__action .app-button--primary:not([disabled]):hover) {
  background: $color-warm-accent-hover;
}

.community-workbench {
  overflow: visible;
  margin-bottom: 0;
  background: transparent;
  border-bottom: 0;
}

.community-workbench--ready .community-workbench__heading {
  min-height: 0;
  padding: 0;
}

.brand-header {
  display: flex;
  box-sizing: border-box;
  min-height: var(--native-navigation-height, 88rpx);
  margin: 0 (-$spacing-2) $spacing-2;
  padding: $spacing-half $spacing-2;
  padding-right: 220rpx;
  align-items: center;
  gap: $spacing-1-5;
  background: #ffffff;
  border-bottom: 2rpx solid $color-border-strong;
}

.brand-header--workspace {
  position: relative;
}

.brand-header__workspace-copy {
  position: absolute;
  left: 50%;
  max-width: 58%;
  transform: translateX(-50%);
}

.brand-header__workspace-name {
  display: block;
  overflow: hidden;
  color: $color-text-primary;
  font-size: 36rpx;
  font-weight: 780;
  line-height: 48rpx;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.brand-header__mark {
  display: grid;
  width: 64rpx;
  height: 64rpx;
  flex: 0 0 64rpx;
  place-items: center;
  overflow: hidden;
  background: transparent;
  border-radius: $radius-sm;
}

.brand-header__logo {
  width: 100%;
  height: 100%;
}

.brand-header__copy {
  display: flex;
  min-width: 0;
  flex: 1;
}

.brand-header__name {
  overflow: hidden;
  color: #1f2329;
  font-size: $font-title;
  font-weight: 780;
  line-height: 52rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-workbench__heading {
  display: flex;
  min-height: 60rpx;
  padding: 2rpx 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  background: transparent;
  position: relative;
}

.community-workbench__identity {
  display: flex;
  min-width: 0;
  max-width: 72%;
  margin: 0 auto;
  flex: 0 1 auto;
  flex-direction: column;
  gap: 0;
  align-items: center;
}

.workspace-empty {
  display: flex;
  margin-top: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1-5;
  background: #fff;
  border-radius: 24rpx;
}

.workspace-empty__title {
  color: $color-text-primary;
  font-size: 32rpx;
  font-weight: 780;
}

.workspace-empty__text {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 1.6;
}

.community-workbench__eyebrow {
  overflow: hidden;
  color: $color-text-muted;
  display: none;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-workbench__title {
  overflow: hidden;
  color: $color-text-primary;
  font-size: 34rpx;
  font-weight: 780;
  line-height: 40rpx;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-workbench__actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-1;
}

.community-workbench__actions {
  position: absolute;
  right: 0;
}

.community-workbench__button::after,
.community-chip::after {
  border: 0;
}

/* 顶行：小区下拉 + 楼栋胶囊横向滚动 + ⋯ 小区菜单，同一行完成全部切换。 */
.context-row {
  display: flex;
  min-height: 72rpx;
  align-items: center;
  gap: 16rpx;
}

.context-row + .context-row {
  margin-top: 8rpx;
}

.context-row--primary {
  justify-content: space-between;
}

.context-row--selectors {
  gap: 12rpx;
}

.context-select {
  position: relative;
  min-width: 0;
  flex: 1 1 0;
}

.context-select__trigger {
  display: flex;
  box-sizing: border-box;
  width: 100%;
  min-height: $touch-min;
  padding: 0 18rpx;
  align-items: center;
  justify-content: space-between;
  gap: 8rpx;
  color: $color-text-primary;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.context-select__label {
  min-width: 0;
  overflow: hidden;
  font-size: 25rpx;
  font-weight: 700;
  line-height: 36rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-select__panel {
  position: absolute;
  z-index: 30;
  top: 100%;
  right: 0;
  left: 0;
  display: flex;
  max-height: 52vh;
  margin-top: 8rpx;
  padding: $spacing-half;
  flex-direction: column;
  overflow-y: auto;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
  box-shadow: 0 16rpx 40rpx -20rpx rgba(31, 35, 41, 0.35);
}

.context-select__option {
  display: flex;
  min-height: $touch-min;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  border-radius: $radius-sm;
}

.context-select__option--active {
  color: $color-primary-text;
  background: $color-primary-soft;
}

.context-select__option-label {
  min-width: 0;
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-select__option--active .context-select__option-label {
  color: $color-primary-text;
}

.context-select__more {
  min-height: $touch-min;
  margin: 6rpx 0 0;
  padding: 0 $spacing-1;
  color: $color-primary-text;
  font-size: 22rpx;
  font-weight: 700;
  text-align: center;
  background: transparent;
  border: 0;
}

.context-select__more::after {
  border: 0;
}

.context-row__name {
  overflow: hidden;
  color: $color-text-primary;
  font-size: 28rpx;
  font-weight: 700;
  line-height: 40rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-row .community-dropdown__trigger {
  min-height: 72rpx;
}

/* 上下文行里的齿轮按钮：与社区菜单触发器统一 88rpx 命中区，避免比右侧 ⋯ 小一圈 */
.context-row .community-menu__trigger {
  width: 88rpx;
  height: 88rpx;
}

.community-menu {
  position: relative;
  display: flex;
  flex: 0 0 auto;
  align-items: center;
}

/* ③ ⋯ 触发器两态（推荐设计）：
 * 未选中（弹层关）= 白底 + 发丝描边 + 次级色 ⋯；
 * 选中（弹层开）= 主色浅底 + 主色描边 + 主色 ⋯，尺寸不变，由 aria-expanded 同步。 */
.community-menu__trigger {
  display: flex;
  box-sizing: border-box;
  width: 88rpx;
  height: 88rpx;
  margin: 0;
  padding: 0;
  align-items: center;
  justify-content: center;
  color: $color-text-secondary;
  font-size: 34rpx;
  font-weight: 800;
  line-height: 1;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.community-menu__trigger--open {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-color: $color-primary-border;
}

.community-menu__panel {
  position: absolute;
  z-index: 20;
  top: 100%;
  right: 0;
  display: flex;
  min-width: 320rpx;
  max-width: 70vw;
  margin-top: 12rpx;
  padding: $spacing-half 12rpx;
  flex-direction: column;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
  box-shadow: 0 16rpx 40rpx -20rpx rgba(31, 35, 41, 0.35);
}

.community-menu__group {
  display: block;
  padding: 8rpx 16rpx 4rpx;
  color: $color-text-faint;
  font-size: 20rpx;
  font-weight: 600;
  letter-spacing: 2rpx;
}

/* 菜单项未选中态 = 无底、无框、无圆角、无阴影，只靠发丝分隔 */
.community-menu__item {
  display: flex;
  box-sizing: border-box;
  width: 100%;
  min-height: 88rpx;
  margin: 0;
  padding: 0 16rpx;
  align-items: center;
  gap: 16rpx;
  color: $color-text-primary;
  font-size: 26rpx;
  font-weight: 600;
  text-align: left;
  background: transparent;
  border: 0;
  border-radius: 0;
}

.community-menu__item::after {
  border: 0;
}

.community-menu__item + .community-menu__item {
  border-top: 2rpx solid $color-border-subtle;
}

/* 选中 / 主操作：浅底 + 圆角 + 主色文字 */
.community-menu__item--hero {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-radius: $radius-control;
}

/* 当前态：弱化文字，不另加底色（避免与「选中」混淆） */
.community-menu__item--on {
  color: $color-text-muted;
}

/* 禁用：降透明度但保留整行命中区 */
.community-menu__item[disabled] {
  opacity: 0.45;
}

.community-menu__ic {
  display: grid;
  flex: 0 0 32rpx;
  place-items: center;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 1;
}

.community-menu__label {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-menu__tail {
  flex: 0 0 auto;
  margin-left: auto;
  color: $color-text-faint;
  font-size: 20rpx;
}

/* 顶区整块固定：标题、小区/楼栋和指标卡一起吸顶，盖住状态栏，户号不能滚进胶囊。 */
.building-sticky {
  position: sticky;
  top: 0;
  z-index: 40;
  background: $color-warm-background;
}

.building-sticky .brand-header {
  min-height: calc(var(--native-navigation-top, 0px) + var(--native-navigation-height, 88rpx));
  padding-top: calc(var(--native-navigation-top, 0px) + #{$spacing-half});
}

.building-context {
  padding: 4rpx 0 12rpx;
  background: $color-warm-background;
}

/* 避难层是特殊楼层行：右侧一条浅灰实心条贯穿户号区，小标签居中，楼层号与标签同一水平线。 */
.floor-refuge-row {
  display: grid;
  grid-template-columns: 64rpx minmax(0, 1fr);
  gap: $spacing-1;
  align-items: center;
}

.floor-refuge-row__bar {
  display: flex;
  min-height: 64rpx;
  align-items: center;
  justify-content: center;
  background: $pm-neutral-200;
  border-radius: 12rpx;
}

.floor-refuge-row__label {
  padding: 2rpx 22rpx;
  color: $pm-neutral-500;
  font-size: 22rpx;
  font-weight: 500;
  line-height: 36rpx;
  letter-spacing: 2rpx;
  background: $pm-neutral-050;
  border-radius: $radius-pill;
}

.community-dropdown {
  position: relative;
  min-width: 0;
  flex: 1;
}

.community-dropdown--inline {
  display: flex;
  min-width: 0;
  flex: 0 0 auto;
}

.community-dropdown__trigger {
  display: inline-flex;
  max-width: 100%;
  min-height: 88rpx;
  padding: 0;
  align-items: center;
  justify-content: flex-start;
  gap: 8rpx;
  color: $color-text-primary;
  background: transparent;
  border: 0;
  border-radius: 0;
}

.community-dropdown__name {
  max-width: 520rpx;
  overflow: hidden;
  font-size: 28rpx;
  font-weight: 700;
  line-height: 40rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-dropdown__panel {
  position: absolute;
  z-index: 20;
  top: 100%;
  left: 0;
  display: flex;
  width: 460rpx;
  max-width: 70vw;
  margin-top: 8rpx;
  padding: $spacing-half;
  flex-direction: column;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
  box-shadow: 0 16rpx 40rpx -20rpx rgba(31, 35, 41, 0.35);
}

.community-dropdown__panel--inline {
  left: 0;
}

.community-dropdown__option {
  display: flex;
  min-height: 72rpx;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  border-radius: $radius-sm;
}

.community-dropdown__option--active {
  color: $color-primary-text;
  background: $color-primary-soft;
}

.community-dropdown__option-name {
  overflow: hidden;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.community-dropdown__option--active .community-dropdown__option-name {
  color: $color-primary-text;
}

.community-dropdown__option-meta {
  flex: 0 0 auto;
  color: $color-text-muted;
  font-size: 20rpx;
}

.community-dropdown__option--active .community-dropdown__option-meta {
  color: $color-primary-text;
  font-weight: 700;
}

.community-dropdown__loading {
  color: $color-text-muted;
  font-size: $font-small;
}

.building-empty-hint {
  display: flex;
  margin-top: $spacing-3;
  padding: $spacing-3;
  flex-direction: column;
  align-items: center;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx dashed $color-border;
  border-radius: $radius-card;
}

.building-empty-hint__title {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 750;
}

.building-empty-hint__description {
  color: $color-text-secondary;
  font-size: $font-small;
  text-align: center;
}

/* 楼栋切换为物小业式横向胶囊：当前楼栋高亮，末尾「＋ 新增」胶囊 */
.building-chips {
  min-width: 0;
  flex: 1 1 auto;
}

.building-chips__track {
  display: inline-flex;
  padding: 4rpx 2rpx;
  gap: 14rpx;
}

.building-chip {
  display: inline-flex;
  min-height: $touch-min;
  margin: 0;
  padding: 0 30rpx;
  flex: 0 0 auto;
  align-items: center;
  color: $color-text-secondary;
  font-size: 26rpx;
  font-weight: 650;
  line-height: 1;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-control;
}

.building-chip--active {
  color: $color-primary-text;
  font-weight: 750;
  background: $color-primary-soft;
  border-color: $color-primary-border;
}

.building-chip--add {
  color: $color-primary;
  background: $color-surface;
  border-color: $color-primary-border;
}.building-chip--manage { flex: 0 0 auto; margin-left: 8rpx; padding: 0 22rpx; color: $color-text-secondary; font-size: 24rpx; font-weight: 700; background: $color-surface; border: 2rpx solid $color-border; }
.building-chip--manage::after { border: 0; }


.building-chip--add::after {
  border: 0;
}

.building-chip__plus {
  font-weight: 700;
}

.outer-rooms-state {
  margin-top: $spacing-2;
  padding: $spacing-3;
  color: #5b6168;
  font-size: $font-small;
  text-align: center;
  background: #ffffff;
  border: 2rpx solid #e8eaee;
  border-radius: $radius-card;
}

.outer-rooms-state--error {
  color: $color-error;
}

.outer-room-grid {
  display: flex;
  /* 单元下拉已占一段间距，这里只留一点缝，避免下拉和图例之间叠出空白带 */
  margin-top: 12rpx;
  flex-direction: column;
  gap: $spacing-1;
}

.outer-room-grid__row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: $spacing-1;
  align-items: start;
}

/* 楼层标签：单行显示（10层 不再换行），宽度跟随内容，垂直居中于整行 */
.outer-room-grid__floor {
  display: flex;
  min-height: 40rpx;
  padding: 2rpx 10rpx;
  align-items: center;
  justify-content: center;
  align-self: center;
  color: $color-primary-text;
  background: $color-primary-soft;
  border-radius: $radius-control;
  font-size: 22rpx;
  font-weight: 700;
  line-height: 36rpx;
  white-space: nowrap;
}

.floor-refuge-row__floor {
  align-self: center;
}

.outer-room-grid__rooms {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: $spacing-half;
  /* scroll-view 内需要按内容宽度撑开，否则 grid 会被压回可视宽度 */
  width: max-content;
  min-width: 100%;
}

/* 每层独立横向滚动：户数多时向右滑查看其余户号，楼层标签固定不动 */
.outer-room-grid__scroll {
  width: 100%;
  min-width: 0;
  white-space: nowrap;
}

/* 方块内的楼层小字：让每户自己带楼层信息，不必回头对照左侧标签 */
.outer-room-cell__floor-no {
  display: block;
  max-width: 100%;
  overflow: hidden;
  color: inherit;
  font-size: 20rpx;
  font-weight: 600;
  line-height: 26rpx;
  opacity: 0.72;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.outer-room-cell {
  position: relative;
  display: flex;
  min-width: 0;
  min-height: 128rpx;
  margin: 0;
  padding: 14rpx 12rpx 12rpx 14rpx;
  box-sizing: border-box;
  align-items: flex-start;
  justify-content: flex-start;
  flex-direction: column;
  gap: 4rpx;
  color: $color-text-secondary;
  text-align: left;
  border: 2rpx solid transparent;
  border-radius: $radius-control;
  box-shadow: 0 2rpx 8rpx rgba(53, 27, 22, 0.08);
}

.outer-room-cell::after { border: 0; }

.outer-room-cell--alert { border-color: #f0b4b6; }

.outer-room-cell--pressed {
  opacity: 0.86;
}

.outer-room-cell__number {
  display: block;
  max-width: 100%;
  overflow: hidden;
  color: inherit;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 34rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 只有真的渲染了客户类型角标才为它让位；无条件让位会让房号在真机上被省略号截断 */
.outer-room-cell--typed .outer-room-cell__number {
  max-width: calc(100% - 34rpx);
}

.outer-room-cell__status {
  display: block;
  max-width: 100%;
  overflow: hidden;
  color: inherit;
  font-size: 22rpx;
  font-weight: 650;
  line-height: 28rpx;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-shadow: 0 1rpx 2rpx rgba(53, 27, 22, 0.14);
}

/* 角标占地会直接挤压房号；格子只有约 59px 内容宽，角标再大就把 “2-04” 顶成 “2-…” */
.outer-room-cell__type {
  position: absolute;
  top: 6rpx;
  right: 6rpx;
  display: flex;
  flex: 0 0 auto;
  width: 36rpx;
  height: 36rpx;
  align-items: center;
  justify-content: center;
  font-size: 24rpx;
  font-weight: 800;
  line-height: 1;
  background: rgba(255, 255, 255, 0.96);
  border-radius: 8rpx;
  box-shadow: 0 0 0 2rpx rgba(255, 255, 255, 0.95);
}

.outer-room-cell__marks {
  display: flex;
  max-width: 100%;
  flex-wrap: wrap;
  gap: 4rpx;
}

.outer-room-cell__mark {
  display: flex;
  width: 22rpx;
  height: 22rpx;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  box-shadow: 0 0 0 2rpx rgba(255, 255, 255, 0.45);
}

.outer-room-cell__mark-glyph {
  color: #ffffff;
  font-size: 12rpx;
  font-weight: 700;
  line-height: 1;
}

.community-operation-notice,
.building-inline-state {
  margin-top: $spacing-2;
}

.building-summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); /* d7 几何：舞台卡 → 指标卡大段间距 16px（311-295） */ margin-top: $spacing-2; padding: 24rpx; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card-v2; box-shadow: $shadow-card-soft; }
.building-summary__item { display: flex; min-width: 0; padding: 0 14rpx; flex-direction: column; border-left: 2rpx solid $color-border-subtle; }
.building-summary__item:first-child { padding-left: 0; border-left: 0; }
.building-summary__item:last-child { padding-right: 0; }
.building-summary__head { display: flex; min-width: 0; align-items: baseline; justify-content: space-between; gap: 6rpx; }
.building-summary__label { flex: 1 1 auto; min-width: 0; overflow: hidden; color: $color-text-muted; font-size: 22rpx; font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }
.building-summary__meta { display: flex; align-items: baseline; justify-content: space-between; gap: 6rpx; margin-top: 4rpx; }
.building-summary__count { color: $color-text-primary; font-size: 30rpx; font-weight: 800; line-height: 1.1; white-space: nowrap; }
.building-summary__count--empty { color: $color-text-faint; }
.building-summary__rate { color: $color-text-faint; font-size: 20rpx; white-space: nowrap; }
.building-summary__percent { flex: 0 0 auto; color: $color-text-muted; font-size: 22rpx; font-weight: 700; white-space: nowrap; }
.building-summary__percent--zero { color: $color-text-faint; }
.building-summary__track { height: 10rpx; margin-top: 14rpx; overflow: hidden; background: $color-border-subtle; border-radius: $radius-pill; }
.building-summary__track-fill { height: 100%; background: $color-primary; border-radius: $radius-pill; }
/* 筛选房源 + 新增户号同一排，各占一半 */
.room-actions-row {
  display: flex;
  margin-top: $spacing-1-5;
  gap: 12rpx;
  align-items: stretch;
}

/* 用百分比定宽：小程序 wxss 对 flex:1 1 0 的解析与 H5 不一致，
   % 宽度在所有端都可靠；gap 12rpx 后每个约占 calc(50% - 6rpx)。 */
.room-actions-row > .room-filter-bar,
.room-actions-row > .room-add-entry {
  display: flex;
  box-sizing: border-box;
  flex: 0 0 calc(50% - 6rpx);
  width: calc(50% - 6rpx);
  min-width: 0;
  margin-top: 0;
}

/* 无新增权限时筛选占满整行 */
.room-actions-row--single > .room-filter-bar {
  flex-basis: 100%;
  width: 100%;
}

.room-add-entry {
  display: flex;
  min-height: $touch-min;
  align-items: center;
  justify-content: center;
  gap: 8rpx;
  background: $color-surface;
  border: 2rpx dashed $color-primary-border;
  border-radius: $radius-pill;
}

.room-add-entry__plus {
  color: $color-primary-text;
  font-size: 32rpx;
  font-weight: 700;
  line-height: 1;
}

.room-add-entry__label {
  color: $color-primary-text;
  font-size: 26rpx;
  font-weight: 700;
}

.room-filter-bar { display: flex; min-height: $touch-min; padding: 22rpx 16rpx; align-items: center; justify-content: center; gap: 10rpx; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card-v2; box-shadow: $shadow-card-soft; }
.room-filter-bar__icon { color: $color-text-faint; font-size: 24rpx; line-height: 1; }
.room-filter-bar__label { color: $color-text-primary; font-size: 26rpx; font-weight: 650; }
.room-filter-bar__count { min-width: 32rpx; padding: 0 10rpx; color: #fff; font-size: 20rpx; font-weight: 700; line-height: 32rpx; text-align: center; background: $color-primary; border-radius: $radius-pill; }
.room-filter-result { display: flex; margin-top: $spacing-1; padding: 0 8rpx; align-items: center; justify-content: space-between; }
.room-filter-result__text { color: $color-text-muted; font-size: 22rpx; }
.room-filter-result__clear { color: $color-primary; font-size: 22rpx; font-weight: 650; }
/* 底部 Tab 的层级高于 40，会把筛选面板的操作行压住，点确定会落到 Tab 上。与户号弹层同层。 */
.room-filter-sheet { position: fixed; z-index: 1000; inset: 0; }
.room-filter-sheet__backdrop { position: absolute; inset: 0; background: rgba(20, 33, 61, 0.44); }
.room-filter-sheet__panel { position: absolute; right: 0; bottom: 0; left: 0; display: flex; padding: 28rpx 32rpx calc(32rpx + env(safe-area-inset-bottom)); flex-direction: column; background: $color-surface; border-radius: 32rpx 32rpx 0 0; }
.room-filter-sheet__header { display: flex; align-items: center; justify-content: space-between; gap: 16rpx; padding-bottom: 20rpx; border-bottom: 2rpx solid $color-border-subtle; }
.room-filter-sheet__title { color: $color-text-primary; font-size: 32rpx; font-weight: 800; }
.room-filter-sheet__close { padding: 0 12rpx; color: $color-text-muted; font-size: 40rpx; line-height: 1; }
.room-filter-sheet__body { max-height: 56vh; padding: 4rpx 0 16rpx; overflow-y: auto; }
/* 整行就是一个选项：点标签、点值、点空白都触发筛选，不再有独立的灰色小按钮。 */
.room-filter-field { display: flex; min-height: 112rpx; padding: 8rpx 0; align-items: center; gap: 24rpx; border-bottom: 2rpx solid $color-border-subtle; }
.room-filter-field:last-child { border-bottom: 0; }
.room-filter-field__label { flex: 0 0 auto; color: $color-text-primary; font-size: 28rpx; font-weight: 650; }
.room-filter-field__control { display: flex; min-width: 0; flex: 1 1 auto; align-items: center; justify-content: flex-end; }
/* 选择区整体放大：值文字与箭头都要够大够点 */
.room-filter-field__value { display: flex; min-width: 0; min-height: 64rpx; padding-left: 16rpx; align-items: center; justify-content: flex-end; gap: 12rpx; }
.room-filter-field__text { overflow: hidden; color: $color-text-secondary; font-size: 28rpx; text-overflow: ellipsis; white-space: nowrap; }
.room-filter-field__chevron { flex: 0 0 auto; color: $color-text-faint; font-size: 30rpx; line-height: 1; }
.room-filter-sheet__actions { display: flex; padding-top: 16rpx; align-items: center; gap: 16rpx; }
.room-filter-sheet__confirm { flex: 2 1 0; padding: 24rpx; color: #fff; font-size: 30rpx; font-weight: 750; text-align: center; background: $color-primary; border-radius: $radius-card-v2; }
.room-filter-sheet__reset { flex: 1 1 0; padding: 24rpx; color: $color-text-secondary; font-size: 28rpx; font-weight: 650; text-align: center; background: $color-surface-muted; border-radius: $radius-card-v2; }
.building-section-heading {
  display: flex;
  padding: $spacing-3 0 $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
}

.building-section-heading__title {
  font-size: $font-title-small;
  font-weight: 700;
}

.building-section-heading__action { flex: 0 0 auto; }

.building-load-more {
  display: flex;
  padding-top: $spacing-2;
  justify-content: center;
}

.building-list {
  padding: 0 $spacing-2;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.building-row {
  display: flex;
  width: 100%;
  min-height: 112rpx;
  margin: 0;
  padding: $spacing-2 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-2;
  color: $color-text-primary;
  text-align: left;
  background: transparent;
  border: 0;
  border-bottom: 2rpx solid $color-border-subtle;
  border-radius: 0;
}

.building-row:active {
  background: $color-primary-soft;
}

.building-row::after {
  border: 0;
}

.building-row__main {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: $spacing-half;
}

.building-row__title-line {
  display: flex;
  align-items: center;
  gap: $spacing-1;
}

.building-row__title {
  min-width: 0;
  overflow: hidden;
  font-size: $font-body-large;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.building-row__status {
  flex: 0 0 auto;
  min-height: 40rpx;
  padding: 2rpx 16rpx;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 650;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
}


.building-row__status--active {
  color: $color-success;
  background: $color-success-soft;
}

.building-row__status--inactive,
.building-row__status--archived {
  color: $color-text-muted;
}

.resident-house-summary {
  display: grid;
  grid-template-columns: minmax(0, 0.72fr) minmax(0, 1.28fr);
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card;
}

.resident-house-summary > view {
  display: flex;
  min-width: 0;
  min-height: 128rpx;
  padding: $spacing-2;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  border-right: 2rpx solid $color-border-subtle;
}

.resident-house-summary > view:last-child { border-right: 0; }
.resident-house-summary__label { color: $color-text-muted; font-size: $font-caption; }
.resident-house-summary__value { color: $color-text-primary; font-size: 40rpx; font-weight: 780; }
.resident-house-summary__name { overflow: hidden; color: $color-text-primary; font-size: $font-body-large; font-weight: 720; text-overflow: ellipsis; white-space: nowrap; }
.resident-house-notice { margin-top: $spacing-2; }
.resident-house-section { margin-top: $spacing-3; }
.resident-house-section__heading { display: flex; min-height: $touch-min; align-items: center; justify-content: space-between; gap: $spacing-2; }
.resident-house-section__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.resident-house-section__count { color: $color-text-muted; font-size: $font-small; }
.resident-house-list { background: $color-surface; border-top: 2rpx solid $color-border; border-bottom: 2rpx solid $color-border; }
.resident-house-row { display: flex; min-height: 128rpx; padding: $spacing-1-5 $spacing-half; align-items: center; justify-content: space-between; gap: $spacing-2; border-bottom: 2rpx solid $color-border-subtle; }
.resident-house-row:last-child { border-bottom: 0; }
.resident-house-row__copy, .resident-house-row__aside { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.resident-house-row__copy { flex: 1; }
.resident-house-row__aside { flex: 0 0 auto; align-items: flex-end; text-align: right; }
.resident-house-row__title { color: $color-text-primary; font-size: $font-small; font-weight: 720; line-height: 38rpx; }
.resident-house-row__meta, .resident-house-row__relation { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.resident-house-row__state { color: $color-primary-text; font-size: $font-caption; font-weight: 700; }

:deep(.building-section-heading__action .app-button--primary),
:deep(.building-inline-state .app-button--secondary) {
  color: $color-text-inverse;
  background: $color-warm-accent;
  border-color: $color-warm-accent;
}

:deep(.building-section-heading__action .app-button--primary:not([disabled]):hover),
:deep(.building-inline-state .app-button--secondary:not([disabled]):hover) {
  background: $color-warm-accent-hover;
}

:deep(.building-inline-state.app-state) {
  color: $color-primary-text;
  background: #ffffff;
  border-color: $color-primary-border;
}

@media (max-width: 360px) {
  .community-workbench__heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .community-workbench__actions {
    right: 0;
    width: auto;
    justify-content: flex-end;
  }

  .community-panel__wide {
    grid-column: auto;
  }

  .building-section-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .resident-house-summary { grid-template-columns: 1fr; }
  .resident-house-summary > view { border-right: 0; border-bottom: 2rpx solid $color-border-subtle; }
  .resident-house-summary > view:last-child { border-bottom: 0; }
  .resident-house-row { align-items: flex-start; flex-direction: column; }
  .resident-house-row__aside { align-items: flex-start; text-align: left; }

}
</style>
