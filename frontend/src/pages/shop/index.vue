<script setup lang="ts">
import { onShareAppMessage, onShow, onUnload } from "@dcloudio/uni-app";
import { computed, nextTick, reactive, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFilterStatusBar from "@/components/base/AppFilterStatusBar.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppSelectField, { type AppSelectOption } from "@/components/base/AppSelectField.vue";
import type { AppStateKind } from "@/components/base/AppStatePanel.vue";
import { useCommunityScope } from "@/composables/useCommunityScope";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import VipLockedOverlay from "@/components/vip/VipLockedOverlay.vue";
import { getCurrentEntitlements } from "@/services/subscriptions";
import { usePullDownRefresh } from "@/composables/usePullDownRefresh";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import {
  getPreviewBuildingList,
  getPreviewShopList,
  shouldUsePreviewData,
} from "@/preview/demo-data";
import ShopFilesSection from "@/pages/shop/components/ShopFilesSection.vue";
import { listShopBills, type ShopBillData } from "@/services/billing";
import {
  meterReadingMetaText,
  meterReadingText,
} from "@/domain/utilities/readings";
import {
  listShopUtilityMeters,
  listShopUtilityRecords,
  type UtilityMeterData,
  type UtilityRecordData,
  type UtilityType,
} from "@/services/utilities";
import {
  buildShopUpdate,
  emptyShopDraft,
  formatBusinessHours,
  parseBusinessHours,
  SHOP_BUSINESS_FILTER_OPTIONS,
  SHOP_BUSINESS_OPTIONS,
  SHOP_OPERATION_FILTER_OPTIONS,
  SHOP_OPERATION_OPTIONS,
  shopBusinessLabel,
  shopOperationLabel,
  shopFeeTotals,
  shopLatestActiveBill,
  shopOwnerBindings,
  emptyShopNumberRule,
  shopNoRange,
  SHOP_BATCH_MAX,
  SHOP_NUMBER_MODE_OPTIONS,
  shopTenantBindings,
  shopSubjectRelationCopy,
  shopUtilityRelationCopy,
  type ShopRelationCopy,
  validateShopDraft,
  type ShopNumberRule,
  type ShopDraft,
  type ShopDraftField,
} from "@/pages/shop/model";
import {
} from "@/pages/shop/shop-cover-cache";
import { STOREFRONT_MAX_ACTIVE } from "@/pages/shop/storefront-image";
import { showOperationError } from "@/utils/feedback";
import {
  createShop,
  deleteShop,
  getShopAggregate,
  updateShop,
  type ShopBusinessType,
  type ShopDetail,
  type FileBindingData,
  type ShopListItem,
  type ShopListSummary,
  type ShopOperationStatus,
  type ShopSubjectBindingData,
} from "@/services/shops";
import { listBuildings, type BuildingListItem } from "@/services/buildings";
import { statisticsApi } from "@/services/statistics";
import {
  getResidentDashboard,
  type ResidentBillData,
  type ResidentShopData,
  type ResidentUtilityData,
} from "@/services/resident";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { useShopsStore } from "@/stores/shops";

const nativeNavigationStyle = getNativeNavigationStyle();

useProtectedPage();

/**
 * 未开通「商铺」模块时，列表仍按默认内容展示，只是压一层蒙版并给开通入口。
 * 判定用套餐权益 shop.enabled（模块级），不用 shop.write（只读用户不该被锁）；
 * 权益读不到时按"未知"处理、不锁——网络抖动不应该把用户挡在门外，写操作仍由服务端兜底。
 */
const shopEntitlement = ref<boolean | null>(null);
const shopLocked = computed(() => shopEntitlement.value === false);

let entitlementTenant = "";

/** 同一小区内只取一次：切页面回来不必重复请求。 */
async function loadShopEntitlement() {
  if (sessionStore.developmentPreview) {
    shopEntitlement.value = true;
    return;
  }
  const tenant = scopeStore.tenantId ?? "";
  if (tenant && tenant === entitlementTenant) return;
  try {
    const result = await getCurrentEntitlements();
    const item = result.entitlements.find((entry) => entry.code === "shop.enabled");
    shopEntitlement.value = item ? item.available : null;
    entitlementTenant = tenant;
  } catch {
    // 取不到就按"未知"处理，下次进入再试
    shopEntitlement.value = null;
    entitlementTenant = "";
  }
}

const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const shopsStore = useShopsStore();

// 微信右上角转发：标题带小区名，路径只带小区标识，接收方走自己的登录与权限校验。
onShareAppMessage(() => ({
  title: `${scopeStore.displayCommunityName || "物业管理助手"} · 商铺`,
  path: "/pages/shop/index",
}));
const {
  visible: communityVisible,
  currentName: communityCurrentName,
  scopeOptions: communityOptions,
  open: communityOpen,
  toggleOpen: toggleCommunityDropdown,
  loadScopes: loadCommunityScopes,
  switchCommunity: switchCommunityScope,
} = useCommunityScope(onCommunitySwitched);
const previewMode = computed(() =>
  shouldUsePreviewData({
    developmentPreview: sessionStore.developmentPreview,
    authenticated: sessionStore.isAuthenticated,
    guestBrowseEnabled: appConfig.guestBrowseEnabled,
  }),
);
const isResident = computed(() => scopeStore.roleCodes.includes("RESIDENT"));
const residentStatus = ref<AppStateKind | "ready">("loading");
const residentError = ref("");
const residentRelationshipNotice = ref("");
const residentShops = ref<ResidentShopData[]>([]);
const residentBills = ref<ResidentBillData[]>([]);
const residentUtilities = ref<ResidentUtilityData[]>([]);

const buildings = ref<BuildingListItem[]>([]);
const filtersOpen = ref(false);
const statusMenuOpen = ref(false);
const buildingMenuOpen = ref(false);
const keyword = ref("");
const buildingFilter = ref("");
const shopLayout = ref<"grid" | "list">("list");
const operationFilter = ref("");
const businessFilter = ref("");
const overdueOnly = ref(false);
const independentBuilding = "__independent__";
/**
 * 服务端列表接口没有“是否独立商铺”条件，选中独立商铺时只能把分页全部拉完再本地过滤。
 * 200 与 shops store 的单次列表保留上限一致，避免无限翻页。
 */
const INDEPENDENT_SCAN_LIMIT = 200;
let quickSearchTimer: ReturnType<typeof setTimeout> | null = null;
const scanningIndependent = ref(false);
const independentScanIncomplete = ref(false);
const filterDraft = reactive({
  keyword: "",
  building: "",
  operation: "",
  business: "",
  overdue: false,
});
const panelOpen = ref(false);
const batchMode = ref(false);
const batchRows = ref<ShopDraft[]>([]);
const batchPerRow = ref(false);
/** 连号批量：编号规则决定门牌号，下面一组是各间共享的字段。 */
const batchRule = reactive<ShopNumberRule>(emptyShopNumberRule());
const batchShared = reactive({
  buildingId: "",
  floorNo: "1",
  areaSqm: "",
  businessType: "retail" as ShopDraft["businessType"],
  operationStatus: "vacant" as ShopDraft["operationStatus"],
});

const selectedShop = ref<ShopListItem | null>(null);
const detailLoading = ref(false);
const submitting = ref(false);
const deletingShop = ref(false);
const panelError = ref("");
const successMessage = ref("");
const subjectBindings = ref<ShopSubjectBindingData[]>([]);
const shopFiles = ref<FileBindingData[]>([]);
const draft = reactive<ShopDraft>(emptyShopDraft());
const fieldErrors = reactive<Partial<Record<ShopDraftField, string>>>({});
/** 待核验是只读的存量状态，新建/编辑不能把 active 商铺改成待核验。 */
const creatableOperationOptions = SHOP_OPERATION_OPTIONS.filter(
  (option) => option.value !== "unverified",
);
const formOperationOptions = computed(() =>
  draft.operationStatus === "unverified"
    ? SHOP_OPERATION_OPTIONS
    : creatableOperationOptions,
);

// 营业时间弹窗
const hoursPickerOpen = ref(false);
/** 详情行的就地编辑：一次只开一行，改的就是表单同一份 draft。 */
type InlineField = "shopNo" | "contact" | "hours" | "address";
const inlineEditField = ref<InlineField | null>(null);
const hoursStart = ref("09:00");
const hoursEnd = ref("22:00");
const hoursError = ref("");

const shopUtilityMeters = ref<UtilityMeterData[]>([]);
const shopUtilityRecords = ref<UtilityRecordData[]>([]);
const shopBills = ref<ShopBillData[]>([]);
const utilityRelation = ref<ShopRelationCopy>({ value: "暂无表计", sub: "尚未登记水电", empty: true });
/** 详情面板的请求代次：连点两家或刷新时，迟到的响应不能再写回面板。 */
let panelRequestVersion = 0;
/** 汇总读取失败要单独标记：不能表现成「当前无待缴费用 / 尚未登记水电表」。 */
const shopFeeLoadFailed = ref(false);
const shopUtilityLoadFailed = ref(false);

/** 详情卡按楼栋物业费的口径展示：待缴金额 + 上一周期。 */
const shopFeeOutstandingCents = computed(() => shopFeeTotals(shopBills.value).outstandingCents);
const shopFeeHasArrears = computed(() => shopFeeOutstandingCents.value > 0);
const shopFeeLatestBill = computed(() => shopLatestActiveBill(shopBills.value));
const shopFeeEmpty = computed(() => shopFeeTotals(shopBills.value).count === 0);
const detailEditing = ref(false);
const filesOpen = ref(false);

// 顶部 KPI（商铺总数/出租率/收缴率）：由统计 dashboard 驱动，无统计权益时优雅隐藏
const shopMetrics = ref<{ total: number; rented: number; rentalRate: string; overdue: number } | null>(null);

const ownerBindings = computed(() => shopOwnerBindings(subjectBindings.value));
const tenantBindings = computed(() => shopTenantBindings(subjectBindings.value));
const ownerRelation = computed(() => shopSubjectRelationCopy(ownerBindings.value, "owner"));
const tenantRelation = computed(() => shopSubjectRelationCopy(tenantBindings.value, "tenant"));


function openSubjectPage(role: "owner" | "tenant", action?: "create" | "bind") {
  const shop = selectedShop.value;
  if (!shop) return;
  const path = role === "owner" ? "/pages/shop-extra/owner/index" : "/pages/shop-extra/tenant/index";
  const query = [`shop_id=${encodeURIComponent(shop.shop_id)}`];
  const defaultCreate =
    !action && (role === "owner" ? ownerBindings.value.length === 0 : tenantBindings.value.length === 0);
  if (action) query.push(`action=${action}`);
  else if (defaultCreate) query.push("action=create");
  uni.navigateTo({ url: `${path}?${query.join("&")}` });
}

function openShopFee() {
  const shop = selectedShop.value;
  if (!shop) return;
  uni.navigateTo({ url: `/pages/shop-extra/fee/index?shop_id=${encodeURIComponent(shop.shop_id)}` });
}

function utilityTypeLabel(type: UtilityType): string {
  return type === "water" ? "水表" : "电表";
}

function meterReadingLabel(meter: UtilityMeterData): string {
  return meterReadingText(meter, shopUtilityRecords.value);
}

function meterReadingMeta(meter: UtilityMeterData): string {
  return meterReadingMetaText(meter, shopUtilityRecords.value);
}


/** 无门头图时用经营类型的首字当缩略图，比一整块渐变色更有信息量。 */
function openShopUtility() {
  const shop = selectedShop.value;
  if (!shop) return;
  uni.navigateTo({ url: `/pages/shop-extra/utility/index?shop_id=${encodeURIComponent(shop.shop_id)}` });
}

/** 与楼栋户号弹层的「去催缴」一致：有欠费先确认，再进详情页登记缴费。 */
function remindShopFee() {
  if (!selectedShop.value) return;
  if (!shopFeeHasArrears.value) {
    openShopFee();
    return;
  }
  uni.showModal({
    title: "确认催缴",
    content: `当前待缴 ${formatMoney(shopFeeOutstandingCents.value)}，进入商铺费详情后可登记缴费。`,
    confirmText: "去催缴",
    success: ({ confirm }) => {
      if (confirm) openShopFee();
    },
  });
}

async function loadShopPanelSummaries(shopId: string, token: number) {
  // 不按年份过滤：跨年欠费与上一年最后一次抄表都要在卡片上体现（与楼栋户号弹层一致）。
  try {
    const billData = await listShopBills(shopId);
    if (token !== panelRequestVersion) return;
    shopBills.value = billData.items;
    shopFeeLoadFailed.value = false;
  } catch {
    if (token !== panelRequestVersion) return;
    shopBills.value = [];
    // 读不到账单要说「读失败」，不能被当成「没有欠费」——催缴口径全靠这张卡。
    shopFeeLoadFailed.value = true;
  }
  try {
    const [utilData, meterData] = await Promise.all([
      listShopUtilityRecords(shopId),
      listShopUtilityMeters(shopId),
    ]);
    if (token !== panelRequestVersion) return;
    utilityRelation.value = shopUtilityRelationCopy(meterData.items, utilData.items);
    shopUtilityMeters.value = meterData.items.filter((meter) => meter.status === "active");
    shopUtilityRecords.value = utilData.items;
    shopUtilityLoadFailed.value = false;
  } catch {
    if (token !== panelRequestVersion) return;
    utilityRelation.value = { value: "暂无表计", sub: "尚未登记水电", empty: true };
    shopUtilityMeters.value = [];
    shopUtilityRecords.value = [];
    shopUtilityLoadFailed.value = true;
  }
}

function inlineInputValue(event: Event): string {
  const detail = (event as unknown as { detail?: { value?: string } }).detail;
  return detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? "";
}

function onInlineShopNoInput(event: Event) {
  draft.shopNo = inlineInputValue(event);
}

function onInlineContactInput(event: Event) {
  draft.contactName = inlineInputValue(event);
}

function onInlineContactPhoneInput(event: Event) {
  // 手机号固定 11 位：多打的字符直接丢掉（不覆盖已有内容），非数字也不落进去
  draft.contactPhone = inlineInputValue(event).replace(/\D/g, "").slice(0, 11);
}

function onInlineAddressInput(event: Event) {
  draft.address = inlineInputValue(event);
}

function beginInlineEdit(field: InlineField) {
  if (!canWrite.value || !selectedShop.value) return;
  intervalCancelInlineEdit();
  inlineEditField.value = field;
}

function intervalCancelInlineEdit() {
  const shop = selectedShop.value as ShopDetail | null;
  if (shop) {
    if (inlineEditField.value === "shopNo") draft.shopNo = shop.shop_no;
    if (inlineEditField.value === "contact") draft.contactName = shop.contact_name ?? "";
    if (inlineEditField.value === "hours") draft.businessHours = shop.business_hours ?? "";
    if (inlineEditField.value === "address") draft.address = shop.address ?? "";
  }
  inlineEditField.value = null;
}

/** 就地编辑只提交变化字段，其余字段保持详情原值不强推。 */
async function saveInlineEdit() {
  const shop = selectedShop.value as ShopDetail | null;
  if (!shop || submitting.value) return;
  submitting.value = true;
  try {
    const validation = validateShopDraft(draft);
    if (!validation.ok) {
      showOperationError(validation.message);
      return;
    }
    const changes = buildShopUpdate(validation.value, shop);
    if (changes === null) {
      inlineEditField.value = null;
      return;
    }
    const next = await updateShop(shop.shop_id, { ...changes, version: shop.version });
    selectedShop.value = { ...shop, ...changes, version: next.version } as ShopDetail;
    inlineEditField.value = null;
    uni.showToast({ title: "已保存", icon: "success" });
    await refreshShopListAndMetrics();
  } catch (error) {
    showOperationError(readableError(error, "商铺资料保存失败"), "保存失败");
  } finally {
    submitting.value = false;
  }
}

function openHoursPicker() {
  const parsed = parseBusinessHours(draft.businessHours);
  hoursStart.value = parsed?.start ?? "09:00";
  hoursEnd.value = parsed?.end ?? "22:00";
  hoursError.value = "";
  hoursPickerOpen.value = true;
}

function confirmHoursPicker() {
  const start = hoursStart.value.trim();
  const end = hoursEnd.value.trim();
  if (!start && !end) {
    draft.businessHours = "";
    hoursError.value = "";
    hoursPickerOpen.value = false;
    return;
  }
  if (!start || !end) {
    hoursError.value = "请同时选择开始与结束时间";
    return;
  }
  if (end <= start) {
    hoursError.value = "结束时间需晚于开始时间";
    return;
  }
  draft.businessHours = formatBusinessHours(start, end);
  hoursError.value = "";
  hoursPickerOpen.value = false;
}

function cancelHoursPicker() {
  hoursError.value = "";
  hoursPickerOpen.value = false;
}

const canWrite = computed(() => scopeStore.hasPermission("shop.write"));
const canWriteBilling = computed(() => scopeStore.hasPermission("shop_fee.record"));
const canWriteUtilities = computed(() => scopeStore.hasPermission("utility_fee.write"));
const canDelete = computed(() => scopeStore.hasPermission("shop.delete"));
const showShopDetail = computed(
  () => Boolean(selectedShop.value) && !batchMode.value && !detailEditing.value,
);
/** 新建与详情编辑走左上返回键，只有详情与批量才用右上关闭键，避免同屏两个关闭入口。 */
/** 只有新建面板是「左返回 + 标题居中」；详情与编辑态都要留右上角 ✕ 退出整个面板。 */
const panelUsesBackButton = computed(() => !selectedShop.value && !batchMode.value);
const panelTitle = computed(() => {
  if (batchMode.value) return "批量新增商铺";
  const shop = selectedShop.value;
  if (!shop) return "新建商铺";
  if (!detailEditing.value) return shop.name ? `${shop.shop_no} · ${shop.name}` : shop.shop_no;
  return `编辑 ${shop.shop_no}`;
});
const detailContact = computed(() => {
  const shop = selectedShop.value;
  if (!shop) return "未填写";
  const phone = shop.contact_phone ? maskShopPhone(shop.contact_phone) : "";
  return [shop.contact_name, phone].filter(Boolean).join(" · ") || "未填写";
});
const detailLocation = computed(() => {
  const shop = selectedShop.value;
  if (!shop) return "";
  return `${shop.building_name || "独立商铺"} · ${shop.floor_no} 层 · ${shop.area_sqm} ㎡`;
});

function maskShopPhone(phone: string): string {
  const digits = phone.replace(/\s+/g, "");
  if (/^1\d{10}$/.test(digits)) return `${digits.slice(0, 3)}****${digits.slice(7)}`;
  return phone.trim();
}

function operationPillClass(status: ShopOperationStatus): string {
  if (status === "self_operated") return "shop-detail__pill--success";
  if (status === "leased") return "shop-detail__pill--info";
  if (status === "renovating") return "shop-detail__pill--warning";
  return "shop-detail__pill--neutral";
}

function startDetailEdit() {
  if (!canWrite.value) return;
  filesOpen.value = false;
  detailEditing.value = true;
}
const hasActiveFilters = computed(() =>
  Boolean(
      keyword.value.trim() ||
      buildingFilter.value ||
      operationFilter.value ||
      businessFilter.value ||
      overdueOnly.value,
  ),
);
const displayedShops = computed(() => {
  if (buildingFilter.value !== independentBuilding) return shopsStore.items;
  return shopsStore.items.filter((shop) => shop.building_id === null);
});

type ShopGroup = {
  key: string;
  buildingLabel: string;
  floorLabel: string;
  sortKey: string;
  vacantCount: number;
  items: ShopListItem[];
};

function floorShortLabel(floorNo: number): string {
  return floorNo < 0 ? `B${Math.abs(floorNo)}` : `${floorNo}F`;
}

function shopListStatusLabel(status: ShopListItem["operation_status"]): string {
  if (status === "leased") return "已出租";
  if (status === "self_operated") return "自营";
  if (status === "vacant") return "空置";
  if (status === "renovating") return "装修中";
  return "待核验";
}

function shopRowSubline(shop: ShopListItem): string {
  if (shop.has_arrears) return "有未缴账单，进入详情处理";
  if (shop.operation_status === "vacant") {
    return shop.contact_name ? `空置 · 联系人 ${shop.contact_name}` : "空置 · 未登记联系人";
  }
  if (shop.operation_status === "leased") return shop.name ? `已出租 · ${shop.name}` : "已出租 · 租户经营中";
  if (shop.operation_status === "self_operated") return shop.name ? `自营 · ${shop.name}` : "自营";
  if (shop.operation_status === "renovating") return "装修中";
  return "待核验";
}

/** 服务端已按楼栋/关键词收窄；这里只对已加载结果按楼栋和楼层分组，不额外扫全量。 */
const shopGroups = computed<ShopGroup[]>(() => {
  const groups = new Map<string, ShopGroup>();
  for (const shop of displayedShops.value) {
    const buildingKey = shop.building_id ?? independentBuilding;
    const buildingLabel = shop.building_id
      ? shop.building_name || "未命名楼栋"
      : "独立商铺";
    const floorLabel = floorShortLabel(shop.floor_no);
    const key = `${buildingKey}:${floorLabel}`;
    const group =
      groups.get(key) ??
      {
        key,
        buildingLabel,
        floorLabel,
        sortKey: `${shop.building_id ? "0" : "1"}:${buildingLabel}:${String(
          shop.floor_no + 1000,
        ).padStart(5, "0")}`,
        vacantCount: 0,
        items: [],
      };
    group.items.push(shop);
    if (shop.operation_status === "vacant") group.vacantCount += 1;
    groups.set(key, group);
  }
  return [...groups.values()].sort((left, right) =>
    left.sortKey.localeCompare(right.sortKey, "zh-CN"),
  );
});

const listSummary = computed<ShopListSummary>(() => {
  if (buildingFilter.value !== independentBuilding) return shopsStore.summary;
  const summary: ShopListSummary = {
    total: 0,
    vacant: 0,
    leased: 0,
    self_operated: 0,
    renovating: 0,
    unverified: 0,
    arrears: 0,
  };
  for (const shop of displayedShops.value) {
    summary.total += 1;
    if (shop.operation_status === "vacant") summary.vacant += 1;
    else if (shop.operation_status === "leased") summary.leased += 1;
    else if (shop.operation_status === "self_operated") summary.self_operated += 1;
    else if (shop.operation_status === "renovating") summary.renovating += 1;
    else if (shop.operation_status === "unverified") summary.unverified += 1;
    if (shop.has_arrears) summary.arrears += 1;
  }
  return summary;
});

const statusChips = computed(() => [
  {
    key: "all",
    label: "全部",
    count: listSummary.value.total,
    active: !operationFilter.value && !overdueOnly.value,
  },
  {
    key: "vacant",
    label: "空置",
    count: listSummary.value.vacant,
    active: operationFilter.value === "vacant" && !overdueOnly.value,
  },
  {
    key: "leased",
    label: "已出租",
    count: listSummary.value.leased,
    active: operationFilter.value === "leased" && !overdueOnly.value,
  },
  {
    key: "arrears",
    label: "欠费",
    count: listSummary.value.arrears,
    active: overdueOnly.value,
  },
]);

function toggleStatusMenu() {
  buildingMenuOpen.value = false;
  statusMenuOpen.value = !statusMenuOpen.value;
}

function toggleBuildingMenu() {
  statusMenuOpen.value = false;
  buildingMenuOpen.value = !buildingMenuOpen.value;
}

function chooseStatusChip(key: string) {
  statusMenuOpen.value = false;
  selectStatusChip(key);
}

function chooseBuildingOption(value: string) {
  buildingMenuOpen.value = false;
  selectBuildingQuick(value);
}

function selectStatusChip(key: string) {
  statusMenuOpen.value = false;
  if (key === "arrears") {
    operationFilter.value = "";
    overdueOnly.value = true;
  } else if (key === "all") {
    operationFilter.value = "";
    overdueOnly.value = false;
  } else {
    operationFilter.value = key;
    overdueOnly.value = false;
  }
  filterDraft.operation = operationFilter.value;
  filterDraft.overdue = overdueOnly.value;
  void loadShops();
}

function onQuickSearchInput(event: Event) {
  const value = (event as unknown as { detail?: { value?: unknown } }).detail?.value;
  keyword.value = typeof value === "string" ? value : "";
  if (quickSearchTimer) clearTimeout(quickSearchTimer);
  quickSearchTimer = setTimeout(() => {
    quickSearchTimer = null;
    void loadShops();
  }, 300);
}

function clearQuickKeyword() {
  if (quickSearchTimer) {
    clearTimeout(quickSearchTimer);
    quickSearchTimer = null;
  }
  keyword.value = "";
  void loadShops();
}
/** 达到扫描上限时不能断言“没有独立商铺”，只说明扫描范围。 */
const independentScanCapped = computed(
  () =>
    buildingFilter.value === independentBuilding &&
    shopsStore.items.length >= INDEPENDENT_SCAN_LIMIT,
);
const filterEmptyText = computed(() => {
  if (buildingFilter.value !== independentBuilding) return "没有符合当前筛选条件的商铺。";
  if (independentScanIncomplete.value) {
    return "商铺列表未能全部加载，暂时无法确认是否还有独立商铺，请重试。";
  }
  if (independentScanCapped.value) {
    return `已扫描前 ${INDEPENDENT_SCAN_LIMIT} 间商铺，仍没有匹配结果；可能还有更多，可用关键词或经营状态缩小范围。`;
  }
  return "没有符合当前筛选条件的商铺。";
});
const filterSummary = computed(() => {
  const parts: string[] = [];
  if (filterDraft.keyword.trim()) parts.push(`关键词「${filterDraft.keyword.trim()}」`);
  const building =
    buildingQuickOptions.value.find((item) => item.value === filterDraft.building)?.label;
  if (building) parts.push(building);
  if (filterDraft.overdue) parts.push("仅看欠费");
  const operation = SHOP_OPERATION_OPTIONS.find(
    (item) => item.value === filterDraft.operation,
  )?.label;
  if (operation) parts.push(operation);
  const business = SHOP_BUSINESS_OPTIONS.find(
    (item) => item.value === filterDraft.business,
  )?.label;
  if (business) parts.push(business);
  return parts.join(" · ") || "全部商铺";
});

function copyFiltersToDraft() {
  filterDraft.keyword = keyword.value;
  filterDraft.building = buildingFilter.value;
  filterDraft.operation = operationFilter.value;
  filterDraft.business = businessFilter.value;
  filterDraft.overdue = overdueOnly.value;
}

function openFilters() {
  copyFiltersToDraft();
  filtersOpen.value = true;
}

function toggleFilters() {
  statusMenuOpen.value = false;
  buildingMenuOpen.value = false;
  if (filtersOpen.value) {
    filtersOpen.value = false;
    return;
  }
  openFilters();
}

function setShopLayout(layout: "grid" | "list") {
  statusMenuOpen.value = false;
  buildingMenuOpen.value = false;
  shopLayout.value = layout;
}

function applyFilters() {
  keyword.value = filterDraft.keyword;
  buildingFilter.value = filterDraft.building;
  operationFilter.value = filterDraft.operation;
  businessFilter.value = filterDraft.business;
  overdueOnly.value = filterDraft.overdue;
  filtersOpen.value = false;
  void loadShops();
}
const buildingOptions = computed<AppSelectOption[]>(() => [
  { value: "", label: "独立商铺，不关联楼栋" },
  ...buildings.value.map((building) => ({
    value: building.building_id,
    label: building.name,
  })),
]);
/** 商铺多时先按楼栋收窄，避免从头滚到尾。 */
const buildingQuickOptions = computed(() => [
  { value: "", label: "全部楼栋" },
  ...buildings.value.map((building) => ({
    value: building.building_id,
    label: building.name,
  })),
  { value: independentBuilding, label: "独立商铺" },
]);
const statusFilterLabel = computed(() => {
  const active = statusChips.value.find((chip) => chip.active);
  return active ? `${active.label} ${active.count}` : "全部";
});
const buildingFilterLabel = computed(
  () =>
    buildingQuickOptions.value.find((option) => option.value === buildingFilter.value)
      ?.label ?? "全部楼栋",
);
/** 筛选为空时保留页面顶部，用一条摘要说明当前生效的条件。 */
const activeFilterSummary = computed(() => {
  const parts: string[] = [];
  if (buildingFilter.value) {
    const building = buildingQuickOptions.value.find(
      (option) => option.value === buildingFilter.value,
    );
    if (building) parts.push(building.label);
  }
  if (keyword.value.trim()) parts.push(`关键词「${keyword.value.trim()}」`);
  if (overdueOnly.value) parts.push("仅看欠费");
  const operation = SHOP_OPERATION_OPTIONS.find(
    (item) => item.value === operationFilter.value,
  )?.label;
  if (operation) parts.push(operation);
  const business = SHOP_BUSINESS_OPTIONS.find(
    (item) => item.value === businessFilter.value,
  )?.label;
  if (business) parts.push(business);
  return parts.join(" · ");
});

function selectBuildingQuick(value: string) {
  buildingMenuOpen.value = false;
  if (buildingFilter.value === value) return;
  buildingFilter.value = value;
  filterDraft.building = value;
  void loadShops();
}
const managementStateDescription = computed(() => {
  if (shopsStore.status === "empty") {
    if (hasActiveFilters.value) return "没有符合当前筛选条件的商铺。";
    if (isResident.value) return "当前账号还没有已核验的商铺关系。";
    return canWrite.value ? "新建第一个商铺后可在这里查看。" : "当前范围内还没有可查看的商铺。";
  }
  return shopsStore.errorMessage;
});
const pageState = computed<AppStateKind | null>(() => {
  // AppPage 在有状态时会隐藏默认插槽；打开创建/编辑面板时必须让表单插槽继续渲染。
  if (panelOpen.value) return null;
  // 独立商铺需要扫完全部分页才有完整结果，扫描期间保持加载态，避免先显示“空”再跳出结果。
  if (scanningIndependent.value) return "loading";
  if (isResident.value) return residentStatus.value === "ready" ? null : residentStatus.value;
  // 筛选无结果时保留筛选栏、楼栋 chips 和列表工具条，只在列表区显示空态。
  if (shopsStore.status === "empty" && hasActiveFilters.value) return null;
  return shopsStore.status === "ready" ? null : shopsStore.status;
});
const pageStateTitle = computed(() => {
  if (scanningIndependent.value) return "正在加载商铺资料";
  if (isResident.value) {
    if (residentStatus.value === "loading") return "正在加载本人商铺";
    if (residentStatus.value === "empty") return "暂无已核验商铺";
    return "本人商铺加载失败";
  }
  if (shopsStore.status === "loading") return "正在加载商铺资料";
  if (shopsStore.status === "empty") return "暂无商铺";
  if (shopsStore.status === "no-permission") return "商铺能力不可用";
  return "商铺加载失败";
});
const pageStateDescription = computed(() => {
  if (scanningIndependent.value) return "正在读取后续分页，以便筛出所有独立商铺。";
  if (isResident.value) {
    if (residentStatus.value === "empty") return "商铺关系由物业核验后显示。";
    return residentError.value || "请检查网络后重新加载。";
  }
  return managementStateDescription.value;
});
/** 空态且可写时不留任何说明文案，交给下面的「新建商铺」按钮表达下一步。 */
const pageStateHideDescription = computed(
  () => !isResident.value && shopsStore.status === "empty" && !!canWrite.value,
);

const pageStateActionLabel = computed(() => {
  if (isResident.value) return residentStatus.value === "error" ? "重新加载" : "";
  if (shopsStore.status === "error") return "重新加载";
  if (shopsStore.status === "empty" && canWrite.value) return "新建商铺";
  return "";
});
/** 一个商铺都没有时，工具栏还没出现，批量入口要跟「新建商铺」一起给出来。 */
const pageStateSecondaryActionLabel = computed(() =>
  !isResident.value && shopsStore.status === "empty" && canWrite.value && !hasActiveFilters.value
    ? "批量新增商铺"
    : "",
);

function consumeStatisticsDrilldown() {
  const detail = uni.getStorageSync("statistics-drilldown") as
    | { route?: string; filters?: Record<string, string | number> }
    | "";
  if (!detail || detail.route !== "/pages/shop/index") return;
  uni.removeStorageSync("statistics-drilldown");
  const buildingId = detail.filters?.building_id;
  const occupancy = detail.filters?.occupancy;
  buildingFilter.value = typeof buildingId === "string" ? buildingId : "";
  operationFilter.value = typeof occupancy === "string" ? occupancy : "";
  overdueOnly.value = detail.filters?.fee_status === "overdue";
  if (buildingFilter.value || operationFilter.value || overdueOnly.value) {
    openFilters();
  }
}

function currentFilters() {
  const buildingId =
    buildingFilter.value && buildingFilter.value !== independentBuilding
      ? buildingFilter.value
      : "";
  return {
    ...(buildingId ? { building_id: buildingId } : {}),
    ...(operationFilter.value
      ? { operation_status: operationFilter.value as ShopOperationStatus }
      : {}),
    ...(businessFilter.value
      ? { business_type: businessFilter.value as ShopBusinessType }
      : {}),
    ...(keyword.value.trim() ? { keyword: keyword.value.trim() } : {}),
    ...(overdueOnly.value ? { overdue_only: true } : {}),
  };
}

function clearFieldErrors() {
  delete fieldErrors.shopNo;
  delete fieldErrors.name;
  delete fieldErrors.floorNo;
  delete fieldErrors.areaSqm;
  delete fieldErrors.contactName;
  delete fieldErrors.contactPhone;
  delete fieldErrors.businessHours;
  delete fieldErrors.address;
}

function resetDraft() {
  Object.assign(draft, emptyShopDraft());
  clearFieldErrors();
  panelError.value = "";
  hoursPickerOpen.value = false;
  hoursError.value = "";
  hoursStart.value = "09:00";
  hoursEnd.value = "22:00";
}

function resetPanelState() {
  // 关闭或删除面板后，任何在途的详情/汇总响应都不能再把旧商铺写回来。
  panelRequestVersion += 1;
  panelOpen.value = false;
  batchMode.value = false;
  detailEditing.value = false;
  filesOpen.value = false;
  batchRows.value = [];
  selectedShop.value = null;
  subjectBindings.value = [];
  shopFiles.value = [];
  shopUtilityMeters.value = [];
  shopUtilityRecords.value = [];
  shopBills.value = [];
  resetDraft();
}

function closePanel() {
  if (submitting.value) return;
  resetPanelState();
}

async function focusShopPanel() {
  await nextTick();
  // #ifdef H5
  document.querySelector<HTMLElement>(".shop-panel")?.focus();
  // #endif
}

function syncShopTabBar(hidden: boolean) {
  if (hidden) {
    uni.hideTabBar({ animation: false, fail() {} });
    return;
  }
  uni.showTabBar({ animation: false, fail() {} });
}

watch([panelOpen, filtersOpen], ([panel, filters]) => {
  syncShopTabBar(panel || filters);
  if (panel) void focusShopPanel();
});

function initializeBatchDraft() {
  batchMode.value = true;
  batchPerRow.value = false;
  batchRows.value = [emptyShopDraft(), emptyShopDraft()];
  const reuse = batchReuseSource.value;
  batchShared.buildingId = reuse?.building_id ?? "";
  batchShared.floorNo = reuse ? String(reuse.floor_no) : "1";
  batchShared.areaSqm = reuse?.area_sqm ?? "";
  batchShared.businessType = reuse?.business_type ?? "retail";
  batchShared.operationStatus = reuse?.operation_status ?? "vacant";
}

function openCreatePanel(mode: "single" | "batch" = "single") {
  statusMenuOpen.value = false;
  buildingMenuOpen.value = false;
  if (!canWrite.value || previewMode.value) return;
  selectedShop.value = null;
  panelError.value = "";
  if (mode === "batch") {
    initializeBatchDraft();
  } else {
    batchMode.value = false;
    resetDraft();
  }
  panelOpen.value = true;
}

function setCreationMode(mode: "single" | "batch") {
  if (selectedShop.value) return;
  if (mode === "batch" && !batchMode.value) {
    initializeBatchDraft();
  } else if (mode === "single" && batchMode.value) {
    batchMode.value = false;
    resetDraft();
  }
  panelError.value = "";
}

function openBatchPanel() {
  openCreatePanel("batch");
}

function addBatchRow() {
  batchRows.value.push(emptyShopDraft());
}

function removeBatchRow(index: number) {
  if (batchRows.value.length <= 1) return;
  batchRows.value.splice(index, 1);
}

const batchRangeCount = computed(() => {
  const value = Number(batchRule.count);
  if (!Number.isFinite(value)) return 1;
  return Math.max(1, Math.min(SHOP_BATCH_MAX, Math.floor(value)));
});

const batchNumbers = computed(() => shopNoRange(batchRule));

/**
 * 沿用上次：列表按 updated_at 倒序，第一项就是最近处理过的铺位。
 * 刚批量建完的铺会排在最前，所以这里的取值等于「上次填的那组」，
 * 不需要另开表存表单快照。
 */
const batchReuseSource = computed<ShopListItem | null>(() => shopsStore.items[0] ?? null);

const batchReuseLabel = computed(() => {
  const shop = batchReuseSource.value;
  if (!shop) return "";
  const business = SHOP_BUSINESS_OPTIONS.find((item) => item.value === shop.business_type)?.label ?? shop.business_type;
  const operation = SHOP_OPERATION_OPTIONS.find((item) => item.value === shop.operation_status)?.label ?? shop.operation_status;
  return `${shop.floor_no}层 · ${shop.area_sqm}㎡ · ${business} · ${operation}`;
});

const batchStartLabel = computed(() =>
  batchRule.mode === "suffix_letter" ? "门牌号" : "起始号",
);

const batchRangeRows = computed<ShopDraft[]>(() => {
  const numbers = batchNumbers.value;
  const length = numbers.length || batchRangeCount.value;
  return Array.from({ length }, (_, index) => ({
    ...emptyShopDraft(),
    buildingId: batchShared.buildingId,
    shopNo: numbers[index] ?? "",
    floorNo: batchShared.floorNo,
    areaSqm: batchShared.areaSqm,
    businessType: batchShared.businessType,
    operationStatus: batchShared.operationStatus,
  }));
});

/** 逐间填写用行数据，连号批量用号段展开的结果。 */
const effectiveBatchRows = computed<ShopDraft[]>(() =>
  batchPerRow.value ? batchRows.value : batchRangeRows.value,
);

const batchRangePreview = computed(() => {
  const numbers = batchNumbers.value;
  if (!numbers.length) return "";
  const shown = numbers.slice(0, 6).join(" · ");
  return `将创建 ${shown}${numbers.length > 6 ? " …" : ""} 共 ${numbers.length} 间`;
});

async function submitBatch() {
  if (submitting.value) return;
  const payloads = [];
  for (const [index, row] of effectiveBatchRows.value.entries()) {
    const validation = validateShopDraft(row);
    if (!validation.ok) {
      panelError.value = batchPerRow.value
        ? `第 ${index + 1} 行：${validation.message}`
        : validation.message;
      return;
    }
    payloads.push(validation.value);
  }
  submitting.value = true;
  panelError.value = "";
  let createdCount = 0;
  try {
    for (const payload of payloads) {
      await createShop(payload);
      createdCount += 1;
    }
    successMessage.value = `已批量创建 ${payloads.length} 个商铺`;
    resetPanelState();
    await refreshShopListAndMetrics();
  } catch (error) {
    // 串行创建：已经建成的那几间不会因为后面失败而回滚，必须如实回报并刷新列表与指标。
    const reason = readableError(error, "批量创建商铺失败");
    if (createdCount > 0) {
      dropCreatedBatchRows(createdCount);
      await refreshShopListAndMetrics();
      showOperationError(
        `已创建 ${createdCount} 间，第 ${createdCount + 1} 间失败：${reason}。面板里剩下的是还没建的。`,
        "批量新增中断",
      );
    } else {
      panelError.value = reason;
    }
  } finally {
    submitting.value = false;
  }
}

/** 批量新建中断后，把已经建好的那几间从待建清单里去掉，避免重试时撞同一批门牌号。 */
function dropCreatedBatchRows(createdCount: number) {
  if (createdCount <= 0) return;
  if (batchPerRow.value) {
    batchRows.value = batchRows.value.slice(createdCount);
    if (!batchRows.value.length) batchRows.value = [emptyShopDraft()];
    return;
  }
  if (batchRule.mode === "suffix_letter") {
    const first = batchRule.letter.trim().charAt(0);
    if (first) batchRule.letter = String.fromCharCode(first.charCodeAt(0) + createdCount);
  } else {
    const step = Number(batchRule.step) || 1;
    batchRule.startNo = String((Number(batchRule.startNo) || 0) + createdCount * step);
  }
  batchRule.count = String(Math.max(1, (Number(batchRule.count) || 1) - createdCount));
}

async function openShop(item: ShopListItem) {
  if (previewMode.value) {
    uni.showToast({ title: "功能预览为只读演示", icon: "none" });
    return;
  }
  panelOpen.value = true;
  detailEditing.value = false;
  filesOpen.value = false;
  selectedShop.value = item;
  detailLoading.value = true;
  panelError.value = "";
  const token = ++panelRequestVersion;
  try {
    const aggregate = await getShopAggregate(item.shop_id);
    // 连点两家时，先点的那家的响应迟到就不能再覆盖面板
    if (token !== panelRequestVersion) return;
    const detail = aggregate.shop;
    applyDetailDraft(detail);
    selectedShop.value = detail;
    subjectBindings.value = aggregate.subjects.items;
    shopFiles.value = aggregate.files;
    void loadShopPanelSummaries(item.shop_id, token);
  } catch (error) {
    if (token !== panelRequestVersion) return;
    panelError.value = readableError(error, "商铺详情加载失败");
  } finally {
    if (token === panelRequestVersion) detailLoading.value = false;
  }
}

/** 详情 → 表单草稿的唯一入口：打开与刷新都要走它，避免两处漏字段或刷新后草稿过期。 */
function applyDetailDraft(detail: ShopDetail) {
  Object.assign(draft, {
    buildingId: detail.building_id ?? "",
    shopNo: detail.shop_no,
    name: detail.name ?? "",
    floorNo: String(detail.floor_no),
    areaSqm: detail.area_sqm,
    businessType: detail.business_type,
    operationStatus: detail.operation_status,
    contactName: detail.contact_name ?? "",
    contactPhone: detail.contact_phone ?? "",
    businessHours: detail.business_hours ?? "",
    address: detail.address ?? "",
    remark: detail.remark ?? "",
  });
}

async function refreshAggregate() {
  const shop = selectedShop.value;
  if (!shop) return;
  const token = panelRequestVersion;
  panelError.value = "";
  try {
    const aggregate = await getShopAggregate(shop.shop_id);
    if (token !== panelRequestVersion) return;
    selectedShop.value = aggregate.shop;
    subjectBindings.value = aggregate.subjects.items;
    shopFiles.value = aggregate.files;
    // 刷新拿到的服务端新值要同步进草稿：否则下一次就地编辑会把过期字段当成变更一起写回去
    if (!detailEditing.value) applyDetailDraft(aggregate.shop);
  } catch (error) {
    if (token !== panelRequestVersion) return;
    // 商铺已在别处删除：关闭面板，别让已删除的名称、状态和按钮继续留在页面上。
    if (error instanceof ApiClientError && error.statusCode === 404) {
      resetPanelState();
      return;
    }
    panelError.value = readableError(error, "商铺聚合详情刷新失败");
  }
}

function showPanelSuccess(message: string) {
  successMessage.value = message;
  uni.showToast({ title: message, icon: "success" });
}

function readableError(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) return error.message;
  if (error instanceof Error && error.message.trim()) return error.message;
  return fallback;
}

async function loadReferenceData() {
  if (previewMode.value) {
    buildings.value = getPreviewBuildingList().items;
    return;
  }
  try {
    const result = await listBuildings();
    buildings.value = result.items;
  } catch {
    buildings.value = [];
  }
  // 楼栋可能在别处被删：本地筛选仍指向不存在的楼栋时，列表会空但标签回落成“全部楼栋”。
  if (
    buildingFilter.value &&
    buildingFilter.value !== independentBuilding &&
    !buildings.value.some((item) => item.building_id === buildingFilter.value)
  ) {
    buildingFilter.value = "";
    filterDraft.building = "";
  }
}

/**
 * 独立商铺没有服务端条件：选中期间把后续分页全部拉完，再用 building_id === null 本地过滤。
 * 请求失败（items 数量不再增长）时立即停止，避免 hasMore 未变导致死循环。
 */
async function scanIndependentShopPages() {
  independentScanIncomplete.value = false;
  let previousCount = shopsStore.items.length;
  while (shopsStore.hasMore && shopsStore.items.length < INDEPENDENT_SCAN_LIMIT) {
    await shopsStore.loadMore();
    if (shopsStore.items.length === previousCount) {
      // 请求失败时 hasMore 不会变，必须在这里停下并如实标记未扫完。
      independentScanIncomplete.value = true;
      break;
    }
    previousCount = shopsStore.items.length;
  }
}

async function fetchShops() {
  if (previewMode.value) {
    shopsStore.setPreview(getPreviewShopList(currentFilters()).items);
    return;
  }
  const scanning = buildingFilter.value === independentBuilding;
  if (scanning) scanningIndependent.value = true;
  try {
    await shopsStore.load(currentFilters());
    if (scanning) await scanIndependentShopPages();
  } finally {
    if (scanning) scanningIndependent.value = false;
  }
}

async function loadShops() {
  successMessage.value = "";
  await fetchShops();
}

/** 增删改都会改变顶部四个指标，列表和指标必须一起刷新，否则 KPI 会停在旧数字。 */
async function refreshShopListAndMetrics() {
  await Promise.all([fetchShops(), loadShopMetrics()]);
}

async function loadMoreShops() {
  if (buildingFilter.value === independentBuilding) {
    scanningIndependent.value = true;
    try {
      await scanIndependentShopPages();
    } finally {
      scanningIndependent.value = false;
    }
  } else {
    await shopsStore.loadMore();
  }
}

function formatPercent(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? `${rounded}%` : `${rounded.toFixed(1)}%`;
}

async function loadShopMetrics() {
  if (isResident.value || previewMode.value) {
    shopMetrics.value = null;
    return;
  }
  // 不在请求前清空：刷新时让旧数字留在原位，避免 KPI 行闪一下再回来。
  const year = new Date().getFullYear();
  try {
    const dashboard = await statisticsApi.getDashboard({ year, data_type: "all" });
    const shop = dashboard.cards.find((card) => card.key === "shop");
    const shopFee = dashboard.cards.find((card) => card.key === "shop_fee");
    if (!shop || shop.key !== "shop") {
      // 该小区没有商铺统计卡（权益不同）：清空，别把上一个小区的数字留在头上
      shopMetrics.value = null;
      return;
    }
    shopMetrics.value = {
      total: shop.total_count,
      rented: shop.leased_count,
      rentalRate: formatPercent(Number(shop.rate)),
      overdue: shopFee && shopFee.key === "shop_fee" ? shopFee.overdue_shops : 0,
    };
  } catch {
    // 无 statistics 权益或接口失败时隐藏 KPI 行，不影响商铺主体
    shopMetrics.value = null;
  }
}

async function loadResidentShops() {
  residentStatus.value = "loading";
  residentError.value = "";
  try {
    const dashboard = await getResidentDashboard();
    residentShops.value = dashboard.shops;
    residentBills.value = dashboard.bills.filter((item) => item.asset_type === "shop");
    residentUtilities.value = dashboard.utilities.filter((item) => item.asset_type === "shop");
    residentRelationshipNotice.value = dashboard.relationship_notice;
    residentStatus.value = dashboard.shops.length ? "ready" : "empty";
  } catch (error) {
    residentShops.value = [];
    residentBills.value = [];
    residentUtilities.value = [];
    residentStatus.value = "error";
    residentError.value = readableError(error, "本人商铺加载失败，请稍后重试");
  }
}

function formatMoney(cents: number): string {
  return `¥${(cents / 100).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function residentRelationLabel(value: string): string {
  const labels: Record<string, string> = {
    owner: "业主",
    tenant: "承租人",
    operator: "经营人",
    contact: "联系人",
  };
  return labels[value] ?? value;
}

function residentShopBills(shopId: string) {
  return residentBills.value.filter((item) => item.asset_id === shopId);
}

function residentShopUtilities(shopId: string) {
  return residentUtilities.value.filter((item) => item.asset_id === shopId);
}

function onCommunitySwitched() {
  keyword.value = "";
  buildingFilter.value = "";
  operationFilter.value = "";
  businessFilter.value = "";
  overdueOnly.value = false;
  filtersOpen.value = false;
  void Promise.all([loadShops(), loadShopMetrics()]);
}

function resetFilters() {
  keyword.value = "";
  buildingFilter.value = "";
  operationFilter.value = "";
  businessFilter.value = "";
  overdueOnly.value = false;
  copyFiltersToDraft();
  filtersOpen.value = false;
  void loadShops();
}

async function submitShop() {
  if (previewMode.value) {
    uni.showToast({ title: "功能预览为只读演示", icon: "none" });
    return;
  }
  if (submitting.value) return;
  clearFieldErrors();
  panelError.value = "";
  let validation;
  try {
    validation = validateShopDraft(draft);
  } catch (error) {
    panelError.value = readableError(error, "商铺表单数据无效，请重新输入");
    uni.showToast({ title: panelError.value, icon: "none" });
    return;
  }
  if (!validation.ok) {
    fieldErrors[validation.field] = validation.message;
    panelError.value = validation.message;
    uni.showToast({ title: validation.message, icon: "none" });
    return;
  }
  submitting.value = true;
  try {
    if (selectedShop.value) {
      const changes = buildShopUpdate(
        validation.value,
        selectedShop.value as ShopDetail,
      );
      if (changes === null) {
        submitting.value = false;
        uni.showToast({ title: "未修改任何资料，无需保存", icon: "none" });
        return;
      }
      await updateShop(selectedShop.value.shop_id, {
        ...changes,
        version: selectedShop.value.version,
      });
      successMessage.value = "商铺资料已更新";
    } else {
      await createShop(validation.value);
      successMessage.value = "商铺已创建并可使用";
    }
    resetPanelState();
    await refreshShopListAndMetrics();
  } catch (error) {
    panelError.value = readableError(error, "商铺资料保存失败");
  } finally {
    submitting.value = false;
  }
}

async function callShop(shop: ShopListItem) {
  if (!shop.contact_phone) return;
  try {
    await uni.makePhoneCall({ phoneNumber: shop.contact_phone });
  } catch {
    uni.showToast({ title: "暂时无法拨打该号码", icon: "none" });
  }
}

async function deleteSelectedShop() {
  if (previewMode.value) {
    uni.showToast({ title: "功能预览为只读演示", icon: "none" });
    return;
  }
  if (deletingShop.value) return;
  const shop = selectedShop.value;
  if (!shop) return;
  const confirmed = await uni.showModal({
    title: "删除商铺",
    content: "删除后商铺及关联业务数据不可恢复，确认继续？",
    confirmText: "确认删除",
    confirmColor: "#d94f4f",
  });
  if (!confirmed.confirm) return;
  deletingShop.value = true;
  panelError.value = "";
  try {
    await deleteShop(shop.shop_id, { version: shop.version });
    successMessage.value = "商铺已删除";
    resetPanelState();
    await refreshShopListAndMetrics();
  } catch (error) {
    panelError.value = readableError(error, "商铺删除失败");
    // 409/404 往往是别处改过或删过：刷新聚合，让版本和服务端事实重新对齐。
    await refreshAggregate().catch(() => {});
  } finally {
    deletingShop.value = false;
  }
}

/** 空态的第二条出路：直接进批量新增面板。 */
function handleSecondaryStateAction() {
  if (previewMode.value || !canWrite.value) return;
  openBatchPanel();
}

function handleStateAction() {
  if (previewMode.value) {
    void loadShops();
    return;
  }
  if (isResident.value) {
    void loadResidentShops();
    return;
  }
  if (shopsStore.status === "empty" && hasActiveFilters.value) {
    resetFilters();
    return;
  }
  if (shopsStore.status === "empty" && canWrite.value) {
    openCreatePanel();
    return;
  }
  void loadShops();
}

/** 下拉刷新与 onShow 共用一条重载路径，两边口径不会漂。 */
async function reloadShopPage(): Promise<unknown> {
  syncShopTabBar(panelOpen.value || filtersOpen.value);
  // 小区列表会随会话与授权变化；只在 setup 时拉一次，切回来就会看到过期或残缺的选项。
  const scopeTasks: Array<Promise<unknown>> = [loadCommunityScopes()];
  if (previewMode.value) {
    consumeStatisticsDrilldown();
    await Promise.all([...scopeTasks, loadReferenceData()]);
    return loadShops();
  }
  if (isResident.value) {
    return Promise.all([...scopeTasks, loadResidentShops()]);
  }
  consumeStatisticsDrilldown();
  // 先校验楼栋选项，再按最终筛选加载商铺；否则楼栋被删时会先发一次失效筛选请求。
  await Promise.all([...scopeTasks, loadReferenceData()]);
  const tasks: Array<Promise<unknown>> = [loadShops(), loadShopMetrics()];
  const openShopId = selectedShop.value?.shop_id ?? "";
  if (openShopId) {
    tasks.push(refreshAggregate(), loadShopPanelSummaries(openShopId, panelRequestVersion));
  }
  return Promise.all(tasks);
}

usePullDownRefresh(reloadShopPage);

onShow(() => {
  void reloadShopPage();
  void loadShopEntitlement();
});
onUnload(() => {
  syncShopTabBar(false);
});

</script>

<template>
  <view class="shop-page" :style="nativeNavigationStyle">
  <view class="page-nav-header"><text class="page-nav-header__title">商铺</text></view>
  <view v-if="communityVisible" class="community-dropdown shop-page__community">
    <view
      class="community-dropdown__trigger"
      role="button"
      aria-label="切换小区"
      @click="toggleCommunityDropdown()"
    >
      <text class="community-dropdown__name">{{ communityCurrentName }}</text>
      <AppIcon name="caret-down" tone="muted" :size="14" decorative />
    </view>
    <view v-if="communityOpen" class="community-dropdown__panel">
      <view
        v-for="option in communityOptions"
        :key="option.key"
        class="community-dropdown__option"
        :class="{ 'community-dropdown__option--active': option.active }"
        role="button"
        @click="switchCommunityScope(option.scope)"
      >
        <text class="community-dropdown__option-name">{{ option.name }}</text>
        <text class="community-dropdown__option-meta">{{ option.meta }}</text>
      </view>
    </view>
  </view>
  <AppPage
    :show-scope-switcher="false"
    :show-scope-context="false"
    :state="pageState"
    :state-title="pageStateTitle"
    :state-description="pageStateDescription"
    :hide-state-description="pageStateHideDescription"
    :state-hide-icon="pageState === 'empty'"
    :state-action-label="pageStateActionLabel"
    :state-secondary-action-label="pageStateSecondaryActionLabel"
    @state-action="handleStateAction"
    @state-secondary-action="handleSecondaryStateAction"
  >
    <view v-if="!isResident" class="shop-summary shop-summary--line" data-testid="shop-summary">
      <view class="shop-summary__item">
        <text class="shop-summary__value">{{ listSummary.total }}</text>
        <text class="shop-summary__label">总铺位</text>
      </view>
      <view class="shop-summary__item">
        <text class="shop-summary__value">{{ listSummary.vacant }}</text>
        <text class="shop-summary__label">空置</text>
      </view>
      <view class="shop-summary__item">
        <text class="shop-summary__value">{{ listSummary.leased }}</text>
        <text class="shop-summary__label">已出租</text>
      </view>
      <view class="shop-summary__item" :class="{ 'shop-summary__item--alert': listSummary.arrears > 0 }">
        <text class="shop-summary__value" :class="{ 'shop-summary__value--alert': listSummary.arrears > 0 }">{{ listSummary.arrears }}</text>
        <text class="shop-summary__label">欠费</text>
      </view>
    </view>

    <view v-if="isResident" class="resident-assets" data-testid="resident-shop-tab">
      <AppNotice
        tone="info"
        title="本人资产只读"
        :description="residentRelationshipNotice"
      />
      <view
        v-for="shop in residentShops"
        :key="shop.shop_id"
        class="resident-asset-card"
      >
        <view class="resident-asset-card__heading">
          <view class="resident-asset-card__copy">
            <text class="resident-asset-card__title">{{ shop.shop_no }}</text>
            <text class="resident-asset-card__meta">
              {{ shop.building_name || "独立商铺" }} · {{ shop.floor_no }} 层 · {{ shop.area_sqm }}㎡
            </text>
          </view>
          <view class="resident-asset-card__aside">
            <text class="resident-asset-card__relation">{{ residentRelationLabel(shop.relation_type) }}</text>
            <text class="resident-asset-card__secondary">{{ shopOperationLabel(shop.operation_status as ShopOperationStatus) }}</text>
          </view>
        </view>
        <view class="resident-asset-card__facts">
          <view>
            <text>商铺费</text>
            <text>
              {{ residentShopBills(shop.shop_id).length
                ? residentShopBills(shop.shop_id).some((item) => item.outstanding_cents > 0)
                  ? `待缴 ${formatMoney(residentShopBills(shop.shop_id).reduce((sum, item) => sum + item.outstanding_cents, 0))}`
                  : "已结清"
                : "暂无账单" }}
            </text>
          </view>
          <view>
            <text>水电记录</text>
            <text>{{ residentShopUtilities(shop.shop_id).length }} 笔</text>
          </view>
        </view>
      </view>
    </view>

    <view v-if="!isResident" class="shop-search-row">
      <view class="shop-search">
        <AppIcon name="magnifying-glass" tone="muted" :size="28" decorative />
        <input
          class="shop-search__input"
          data-testid="shop-quick-search"
          :value="keyword"
          placeholder="搜索门牌号 / 商户 / 联系人"
          confirm-type="search"
          @input="onQuickSearchInput"
        />
        <text v-if="keyword" class="shop-search__clear" role="button" aria-label="清空搜索" @click="clearQuickKeyword">×</text>
      </view>
      <view
        class="shop-search__filter shop-toolbar__filter"
        :class="{ 'shop-search__filter--active': filtersOpen || hasActiveFilters }"
        role="button"
        aria-label="筛选商铺"
        @click="toggleFilters"
      >
        <view class="shop-toolbar__filter-ico" aria-hidden="true">
          <view class="shop-toolbar__filter-bar shop-toolbar__filter-bar--wide" />
          <view class="shop-toolbar__filter-bar shop-toolbar__filter-bar--mid" />
          <view class="shop-toolbar__filter-bar shop-toolbar__filter-bar--narrow" />
        </view>
        <text v-if="filtersOpen || hasActiveFilters" class="shop-search__filter-dot" />
      </view>
    </view>

    <view v-if="!isResident" class="shop-filter-bar">
      <view
        class="shop-filter-select"
        :class="{ 'shop-filter-select--active': statusMenuOpen || operationFilter || overdueOnly }"
        role="button"
        aria-label="筛选经营状态"
        data-testid="shop-status-select"
        @click="toggleStatusMenu"
      >
        <text class="shop-filter-select__label">状态</text>
        <text class="shop-filter-select__value">{{ statusFilterLabel }}</text>
        <AppIcon name="caret-down" tone="muted" :size="14" decorative />
      </view>
      <view
        class="shop-filter-select"
        :class="{ 'shop-filter-select--active': buildingMenuOpen || buildingFilter }"
        role="button"
        aria-label="筛选楼栋"
        data-testid="shop-building-select"
        @click="toggleBuildingMenu"
      >
        <text class="shop-filter-select__label">楼栋</text>
        <text class="shop-filter-select__value">{{ buildingFilterLabel }}</text>
        <AppIcon name="caret-down" tone="muted" :size="14" decorative />
      </view>

      <view v-if="statusMenuOpen" class="shop-filter-menu" data-testid="shop-status-menu">
        <view
          v-for="chip in statusChips"
          :key="`status-${chip.key}`"
          class="shop-filter-option"
          :class="{ 'shop-filter-option--active': chip.active }"
          role="button"
          :aria-pressed="chip.active"
          :data-testid="`shop-status-option-${chip.key}`"
          @click="chooseStatusChip(chip.key)"
        >
          <text>{{ chip.label }}</text>
          <text class="shop-filter-option__count">{{ chip.count }}</text>
          <AppIcon v-if="chip.active" name="check-circle" tone="primary" :size="16" decorative />
        </view>
      </view>

      <view v-if="buildingMenuOpen" class="shop-filter-menu" data-testid="shop-building-menu">
        <view
          v-for="option in buildingQuickOptions"
          :key="`building-${option.value || 'all'}`"
          class="shop-filter-option"
          :class="{ 'shop-filter-option--active': buildingFilter === option.value }"
          role="button"
          :aria-pressed="buildingFilter === option.value"
          :data-testid="`shop-building-option-${option.value || 'all'}`"
          @click="chooseBuildingOption(option.value)"
        >
          <text>{{ option.label }}</text>
          <AppIcon
            v-if="buildingFilter === option.value"
            name="check-circle"
            tone="primary"
            :size="16"
            decorative
          />
        </view>
      </view>
    </view>

    <AppFilterStatusBar
      v-if="!isResident && shopsStore.status === 'empty' && hasActiveFilters"
      class="shop-filter-status"
      :summary="activeFilterSummary"
      @clear="resetFilters"
    />

    <view v-if="!isResident" class="shop-toolbar">
      <view class="shop-toolbar__meta">
        <text class="shop-toolbar__count">
          {{ buildingFilter === independentBuilding
            ? `独立商铺 ${displayedShops.length} 间 · 已扫描 ${shopsStore.items.length} 间`
            : hasActiveFilters ? `已加载 ${displayedShops.length} 间` : `共 ${listSummary.total} 间` }}
        </text>
        <text v-if="hasActiveFilters" class="shop-toolbar__active">{{ activeFilterSummary }}</text>
      </view>
      <view class="shop-toolbar__actions">
        <view
          v-if="canWrite && !previewMode"
          class="shop-toolbar__create"
          role="button"
          aria-label="新增商铺"
          @click="openCreatePanel()"
        >
          <AppIcon name="add" tone="inverse" :size="24" decorative />
          <text>新增商铺</text>
        </view>
        <view class="shop-list-head__layout">
          <view
            class="shop-list-head__button"
            :class="{ 'shop-list-head__button--active': shopLayout === 'list' }"
            role="button"
            aria-label="列表视图"
            @click="setShopLayout('list')"
          >列表</view>
          <view
            class="shop-list-head__button"
            :class="{ 'shop-list-head__button--active': shopLayout === 'grid' }"
            role="button"
            aria-label="网格视图"
            @click="setShopLayout('grid')"
          >网格</view>
        </view>
      </view>
    </view>

    <view v-if="!isResident && filtersOpen" class="shop-filter-layer">
      <view class="shop-filter-layer__scrim" role="button" aria-label="关闭筛选" @click="filtersOpen = false" />
      <view class="shop-filter-sheet" role="dialog" aria-modal="true" aria-label="商铺筛选">
        <view class="shop-filter-sheet__grab" aria-hidden="true" />
        <view class="shop-filter-sheet__header">
          <text class="shop-filter-sheet__title">筛选</text>
          <text class="shop-filter-sheet__summary">{{ filterSummary }}</text>
        </view>
        <scroll-view class="shop-filter-sheet__body" scroll-y>
          <text class="shop-filter-sheet__label">关键词</text>
          <view class="shop-filter-sheet__search">
            <AppIcon name="magnifying-glass" tone="muted" :size="30" decorative />
            <input
              v-model="filterDraft.keyword"
              class="shop-filter-sheet__input"
              placeholder="搜索商户门牌号/名称/楼栋名或联系人"
              confirm-type="search"
            />
          </view>

          <text class="shop-filter-sheet__label">所属楼栋</text>
          <view class="shop-filter-sheet__chips">
            <view
              role="button"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.building === '' }"
              :aria-pressed="filterDraft.building === ''"
              @click="filterDraft.building = ''"
            >全部</view>
            <view
              v-for="building in buildings"
              :key="building.building_id"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.building === building.building_id }"
              :aria-pressed="filterDraft.building === building.building_id"
              @click="filterDraft.building = building.building_id"
            >{{ building.name }}</view>
            <view
              role="button"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.building === independentBuilding }"
              :aria-pressed="filterDraft.building === independentBuilding"
              @click="filterDraft.building = independentBuilding"
            >独立商铺</view>
          </view>

          <text class="shop-filter-sheet__label">经营状态</text>
          <view class="shop-filter-sheet__chips">
            <view
              v-for="option in SHOP_OPERATION_FILTER_OPTIONS"
              :key="`operation-${option.value || 'all'}`"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.operation === option.value }"
              :aria-pressed="filterDraft.operation === option.value"
              @click="filterDraft.operation = option.value"
            >{{ option.label }}</view>
          </view>

          <text class="shop-filter-sheet__label">经营类型</text>
          <view class="shop-filter-sheet__chips">
            <view
              v-for="option in SHOP_BUSINESS_FILTER_OPTIONS"
              :key="`business-${option.value || 'all'}`"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.business === option.value }"
              :aria-pressed="filterDraft.business === option.value"
              @click="filterDraft.business = option.value"
            >{{ option.label }}</view>
          </view>

          <text class="shop-filter-sheet__label">欠费</text>
          <view class="shop-filter-sheet__chips">
            <view
              role="button"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': !filterDraft.overdue }"
              :aria-pressed="!filterDraft.overdue"
              @click="filterDraft.overdue = false"
            >全部</view>
            <view
              role="button"
              class="shop-filter-chip"
              :class="{ 'shop-filter-chip--active': filterDraft.overdue }"
              :aria-pressed="filterDraft.overdue"
              @click="filterDraft.overdue = true"
            >仅看欠费</view>
          </view>
        </scroll-view>
        <view class="shop-filter-sheet__footer">
          <AppButton variant="secondary" :block="false" @click="resetFilters">清除</AppButton>
          <AppButton :block="false" @click="applyFilters">应用筛选</AppButton>
        </view>
      </view>
    </view>

            <AppNotice
      v-if="!isResident && successMessage"
      class="shop-notice"
      tone="success"
      title="操作完成"
      :description="successMessage"
    />
    <AppNotice
      v-if="!isResident && shopsStore.errorMessage && shopsStore.status === 'ready'"
      class="shop-notice"
      tone="error"
      title="部分操作未完成"
      :description="shopsStore.errorMessage"
    />
    <AppNotice
      v-if="previewMode"
      class="shop-notice"
      tone="info"
      title="功能预览"
      description="当前展示本地演示数据，仅支持浏览，不会创建或修改真实商铺数据。"
    />

    <view v-if="!isResident && hasActiveFilters && !displayedShops.length && (shopsStore.status === 'empty' || shopsStore.status === 'ready')" class="shop-filter-empty">
      {{ filterEmptyText }}
    </view>
    <view v-if="!isResident" class="shop-list-wrap" :class="{ 'shop-list-wrap--locked': shopLocked, 'shop-list--locked': shopLocked }">
      <view v-if="shopLayout === 'list'" class="shop-groups" :class="{ 'shop-groups--locked': shopLocked }">
        <view v-for="group in shopGroups" :key="group.key" class="shop-group">
          <view class="shop-group__head">
            <view class="shop-group__title">
              <text>{{ group.buildingLabel }}</text>
              <text class="shop-group__floor">{{ group.floorLabel }}</text>
            </view>
            <text class="shop-group__meta">
              {{ group.items.length }} 间
              <text v-if="group.vacantCount" class="shop-group__vacant">· 空置 {{ group.vacantCount }}</text>
            </text>
          </view>
          <view class="shop-list shop-list--compact">
            <view
              v-for="shop in group.items"
              :key="shop.shop_id"
              class="shop-row shop-row--compact"
              :class="{ 'shop-row--alert': shop.has_arrears }"
              data-testid="shop-card"
              role="button"
              :aria-label="`${shop.shop_no} ${shopListStatusLabel(shop.operation_status)}`"
              hover-class="shop-row--pressed"
              @click="openShop(shop)"
            >
              <view class="shop-row__no-block">
                <text class="shop-row__no">{{ shop.shop_no }}</text>
                <text class="shop-row__kind">{{ shopBusinessLabel(shop.business_type) }}</text>
              </view>
              <view class="shop-row__copy">
                <view class="shop-row__top">
                  <text class="shop-row__meta">{{ floorShortLabel(shop.floor_no) }} · {{ shop.area_sqm }}㎡</text>
                  <text v-if="shop.has_arrears" class="shop-row__alert">欠费</text>
                </view>
                <text class="shop-row__sub">{{ shopRowSubline(shop) }}</text>
              </view>
              <view class="shop-row__end">
                <text
                  class="shop-row__status"
                  :class="`shop-row__status--${shop.operation_status}`"
                >{{ shopListStatusLabel(shop.operation_status) }}</text>
                <text class="shop-row__arrow" aria-hidden="true">›</text>
              </view>
            </view>
          </view>
        </view>
      </view>

      <view v-else class="shop-groups shop-groups--grid" :class="{ 'shop-groups--locked': shopLocked }">
        <view v-for="group in shopGroups" :key="group.key" class="shop-group">
          <view class="shop-group__head">
            <view class="shop-group__title">
              <text>{{ group.buildingLabel }}</text>
              <text class="shop-group__floor">{{ group.floorLabel }}</text>
            </view>
            <text class="shop-group__meta">
              {{ group.items.length }} 间
              <text v-if="group.vacantCount" class="shop-group__vacant">· 空置 {{ group.vacantCount }}</text>
            </text>
          </view>
          <view class="shop-grid">
            <view
              v-for="shop in group.items"
              :key="shop.shop_id"
              class="shop-tile"
              :class="{ 'shop-tile--alert': shop.has_arrears }"
              data-testid="shop-card"
              role="button"
              :aria-label="`${shop.shop_no} ${shopListStatusLabel(shop.operation_status)}`"
              hover-class="shop-tile--pressed"
              @click="openShop(shop)"
            >
              <view class="shop-tile__top">
                <text class="shop-tile__no">{{ shop.shop_no }}</text>
                <text class="shop-tile__dot" :class="`shop-tile__dot--${shop.operation_status}`" />
              </view>
              <text class="shop-tile__meta">{{ shopBusinessLabel(shop.business_type) }} · {{ shop.area_sqm }}㎡</text>
              <view class="shop-tile__foot">
                <text class="shop-tile__status">{{ shopListStatusLabel(shop.operation_status) }}</text>
                <text v-if="shop.has_arrears" class="shop-tile__alert">欠费</text>
              </view>
            </view>
          </view>
        </view>
      </view>
    </view>

    <AppButton
      v-if="!isResident && shopsStore.hasMore"
      class="shop-more"
      variant="secondary"
      :loading="shopsStore.loadingMore"
      @click="loadMoreShops()"
    >
      加载更多
    </AppButton>

    <view v-if="!isResident && panelOpen" class="shop-panel-layer">
      <view class="shop-panel-layer__scrim" role="button" aria-label="关闭商铺编辑区" @click="closePanel" />
      <view
        class="shop-panel"
        :class="{
          'shop-panel--create': !selectedShop && !batchMode,
          'shop-panel--detail': showShopDetail,
        }"
        role="dialog"
        aria-modal="true"
        :aria-label="panelTitle"
        tabindex="-1"
      >
        <view v-if="showShopDetail" class="shop-panel__grab" />
        <view
          class="shop-panel__header"
          :class="{
            'shop-panel__header--form': !selectedShop && !batchMode,
            'shop-panel__header--detail': showShopDetail,
            'shop-panel__header--edit': detailEditing,
          }"
        >
          <view
            v-if="!selectedShop && !batchMode"
            class="shop-panel__back"
            role="button"
            aria-label="返回"
            @click="closePanel"
          >
            <AppIcon name="arrow-right" tone="navy" :size="36" decorative />
          </view>
          <view
            v-else-if="detailEditing"
            class="shop-panel__back"
            role="button"
            aria-label="返回详情"
            @click="detailEditing = false"
          >
            <AppIcon name="arrow-right" tone="navy" :size="36" decorative />
          </view>
          <view class="shop-panel__heading">
            <text class="shop-panel__title" :class="{ 'shop-detail__title': showShopDetail }">{{ panelTitle }}</text>
            <view v-if="showShopDetail && selectedShop" class="shop-detail__meta">
              <text class="shop-detail__pill shop-detail__pill--outline">
                {{ shopBusinessLabel(selectedShop.business_type) }}
              </text>
              <text class="shop-detail__pill" :class="operationPillClass(selectedShop.operation_status)">
                {{ shopOperationLabel(selectedShop.operation_status) }}
              </text>
              <text class="shop-detail__place">{{ detailLocation }}</text>
            </view>
            <text v-else-if="batchMode" class="shop-panel__subtitle">一次可建多间相邻铺位</text>
          </view>
          <view
            v-if="!panelUsesBackButton"
            class="shop-panel__close"
            role="button"
            aria-label="关闭"
            data-testid="shop-panel-close"
            @click="closePanel"
          >
            <image class="shop-panel__close-icon" src="/static/figma/close.png" mode="aspectFit" />
          </view>
        </view>

        <view
          v-if="!selectedShop"
          class="shop-create-mode"
          role="tablist"
          aria-label="创建方式"
          data-testid="shop-create-mode"
        >
          <view
            class="shop-create-mode__item"
            :class="{ 'shop-create-mode__item--active': !batchMode }"
            role="tab"
            :aria-selected="!batchMode"
            data-testid="shop-create-mode-single"
            @click="setCreationMode('single')"
          >单个创建</view>
          <view
            class="shop-create-mode__item"
            :class="{ 'shop-create-mode__item--active': batchMode }"
            role="tab"
            :aria-selected="batchMode"
            data-testid="shop-create-mode-batch"
            @click="setCreationMode('batch')"
          >批量创建</view>
        </view>

        <view v-if="detailLoading" class="shop-panel__loading">正在读取商铺详情…</view>
        <scroll-view v-else class="shop-panel__body" scroll-y>
          <AppNotice
            v-if="panelError"
            tone="error"
            title="操作未完成"
            :description="panelError"
          />
          <view class="shop-form">
            <template v-if="batchMode">
              <template v-if="!batchPerRow">
                <AppSelectField v-model="batchShared.buildingId" label="所属楼栋" :options="buildingOptions" />
                <view v-if="batchReuseSource" class="batch-reuse" data-testid="shop-batch-reuse">
                  <text class="batch-reuse__text">已沿用最近铺位：{{ batchReuseLabel }}</text>
                  <text class="batch-reuse__hint">下面可以改</text>
                </view>
                <text class="batch-range__title">门牌号怎么编</text>
                <view class="batch-mode">
                  <view
                    v-for="option in SHOP_NUMBER_MODE_OPTIONS"
                    :key="option.value"
                    class="batch-mode__item"
                    :class="{ 'batch-mode__item--on': batchRule.mode === option.value }"
                    role="button"
                    :data-testid="`shop-batch-mode-${option.value}`"
                    @click="batchRule.mode = option.value"
                  >{{ option.label }}</view>
                </view>
                <view class="shop-form__grid shop-form__grid--pair">
                  <AppFormField v-model="batchRule.startNo" :label="batchStartLabel" placeholder="如 101" />
                  <AppFormField v-model="batchRule.count" label="数量（间）" input-type="number" />
                </view>
                <view class="shop-form__grid shop-form__grid--pair">
                  <AppFormField
                    v-if="batchRule.mode !== 'numeric'"
                    v-model="batchRule.letter"
                    :label="batchRule.mode === 'suffix_letter' ? '从哪个字母起' : '字母前缀'"
                    placeholder="如 A"
                  />
                  <AppFormField
                    v-if="batchRule.mode !== 'suffix_letter'"
                    v-model="batchRule.step"
                    label="间隔"
                    input-type="number"
                    help="常规留 1"
                  />
                </view>
                <view v-if="batchRangePreview" class="batch-range__preview shop-form__grid--full" data-testid="shop-batch-preview">
                  {{ batchRangePreview }}
                </view>
                <text v-else class="batch-range__hint">填起始号后这里会显示将生成的号段。</text>
                <text class="batch-range__title">这 {{ batchRangeCount }} 间的共同信息</text>
                <view class="shop-form__grid shop-form__grid--pair">
                  <AppFormField v-model="batchShared.floorNo" label="楼层" placeholder="地下层填写负数" input-type="number" />
                  <AppFormField v-model="batchShared.areaSqm" label="面积（㎡）" input-type="digit" />
                </view>
                <view class="shop-form__grid shop-form__grid--pair">
                  <AppSelectField v-model="batchShared.businessType" label="经营类型" :options="SHOP_BUSINESS_OPTIONS" />
                  <AppSelectField v-model="batchShared.operationStatus" label="经营状态" :options="creatableOperationOptions" />
                </view>
                <text class="batch-range__hint">面积按每间填，逐间不同的话建完再单独改。</text>
                <AppButton variant="secondary" :disabled="submitting" data-testid="shop-batch-switch-perrow" @click="batchPerRow = true">
                  改成逐间填写
                </AppButton>
                <AppButton :loading="submitting" :disabled="submitting" data-testid="submit-shop-batch" @click="submitBatch">
                  创建{{ batchRangeCount > 1 ? ` ${batchRangeCount} 间` : "" }}商铺
                </AppButton>
              </template>
              <template v-else>
                <view v-for="(row, index) in batchRows" :key="index" class="batch-row">
                  <view class="batch-row__heading">
                    <text>商铺 {{ index + 1 }}</text>
                    <view
                      class="batch-row__remove"
                      :class="{ 'batch-row__remove--disabled': batchRows.length <= 1 }"
                      role="button"
                      aria-label="移除"
                      data-testid="shop-batch-row-remove"
                      @click="batchRows.length <= 1 ? undefined : removeBatchRow(index)"
                    >
                      移除
                    </view>
                  </view>
                  <view class="shop-form__grid shop-form__grid--locate">
                    <AppSelectField v-model="row.buildingId" label="所属楼栋" :options="buildingOptions" />
                    <AppFormField v-model="row.floorNo" label="楼层" placeholder="地下层填写负数" input-type="number" />
                  </view>
                  <view class="shop-form__grid shop-form__grid--pair">
                    <AppFormField v-model="row.shopNo" label="商户门牌号" />
                    <AppFormField v-model="row.areaSqm" label="面积（㎡）" input-type="digit" />
                  </view>
                  <view class="shop-form__grid shop-form__grid--pair">
                    <AppSelectField v-model="row.businessType" label="经营类型" :options="SHOP_BUSINESS_OPTIONS" />
                    <AppSelectField v-model="row.operationStatus" label="经营状态" :options="creatableOperationOptions" />
                  </view>
                </view>
                <AppButton variant="secondary" :disabled="submitting" @click="addBatchRow">新增一行</AppButton>
                <AppButton variant="secondary" :disabled="submitting" @click="batchPerRow = false">改回连号批量</AppButton>
                <AppButton :loading="submitting" :disabled="submitting" data-testid="submit-shop-batch" @click="submitBatch">
                  保存 {{ batchRows.length }} 个商铺
                </AppButton>
              </template>
            </template>
            <template v-else-if="showShopDetail && selectedShop">
            <view class="shop-detail__facts">
              <view v-if="inlineEditField === 'shopNo'" class="shop-kv shop-kv--editing">
                <text class="shop-kv__k">商户门牌号</text>
                <input
                  class="shop-kv__input"
                  :value="draft.shopNo"
                  :maxlength="32"
                  placeholder="如 205"
                  aria-label="商户门牌号"
                  @input="onInlineShopNoInput"
                />
                <text
                  class="shop-kv__edit-action"
                  role="button"
                  data-testid="shop-detail-inline-save"
                  @click="saveInlineEdit"
                >确定</text>
                <text
                  class="shop-kv__edit-action shop-kv__edit-action--ghost"
                  role="button"
                  data-testid="shop-detail-inline-cancel"
                  @click="intervalCancelInlineEdit"
                >取消</text>
              </view>
              <view
                v-else
                class="shop-kv"
                :class="{ 'shop-kv--action': canWrite }"
                role="button"
                aria-label="编辑商户门牌号"
                data-testid="shop-detail-fact"
                @click="canWrite ? beginInlineEdit('shopNo') : undefined"
              >
                <text class="shop-kv__k">商户门牌号</text>
                <text class="shop-kv__v">{{ selectedShop.shop_no }}</text>
                <text v-if="canWrite" class="shop-kv__chev" aria-hidden="true">›</text>
              </view>
              <view v-if="inlineEditField === 'contact'" class="shop-kv shop-kv--editing shop-kv--stacked">
                <text class="shop-kv__k">联系人</text>
                <view class="shop-kv__stack-field">
                  <text class="shop-kv__stack-label">姓名</text>
                  <input
                    class="shop-kv__input"
                    :value="draft.contactName"
                    :maxlength="80"
                    placeholder="请输入联系人"
                    aria-label="联系人姓名"
                    data-testid="shop-detail-inline-name"
                    @input="onInlineContactInput"
                  />
                </view>
                <view class="shop-kv__stack-field">
                  <text class="shop-kv__stack-label">手机号</text>
                  <input
                    class="shop-kv__input"
                    :value="draft.contactPhone"
                    type="number"
                    :maxlength="11"
                    placeholder="请输入 11 位手机号"
                    aria-label="联系人手机号"
                    data-testid="shop-detail-inline-phone"
                    @input="onInlineContactPhoneInput"
                  />
                </view>
                <view class="shop-kv__stack-actions">
                  <view
                    class="shop-kv__action-btn shop-kv__action-btn--primary"
                    role="button"
                    data-testid="shop-detail-inline-save"
                    @click="saveInlineEdit"
                  >确定</view>
                  <view
                    class="shop-kv__action-btn"
                    role="button"
                    data-testid="shop-detail-inline-cancel"
                    @click="intervalCancelInlineEdit"
                  >取消</view>
                </view>
              </view>
              <view
                v-else
                class="shop-kv"
                :class="{ 'shop-kv--action': canWrite }"
                role="button"
                aria-label="编辑联系人"
                data-testid="shop-detail-fact"
                @click="canWrite ? beginInlineEdit('contact') : undefined"
              >
                <text class="shop-kv__k">联系人</text>
                <text class="shop-kv__v" :class="{ 'shop-kv__v--muted': detailContact === '未填写' }">{{ detailContact }}</text>
                <text v-if="canWrite" class="shop-kv__chev" aria-hidden="true">›</text>
              </view>
              <view v-if="inlineEditField === 'hours'" class="shop-kv shop-kv--editing">
                <text class="shop-kv__k">营业时间</text>
                <view
                  class="shop-hours__trigger shop-kv__trigger"
                  role="button"
                  data-testid="shop-detail-inline-hours"
                  :aria-label="draft.businessHours ? `营业时间 ${draft.businessHours}` : '选择营业时间'"
                  @click="openHoursPicker"
                >
                  <text
                    class="shop-hours__value"
                    :class="{ 'shop-hours__value--placeholder': !draft.businessHours }"
                  >{{ draft.businessHours || "点击选择营业时间" }}</text>
                  <AppIcon name="hourglass" tone="muted" :size="30" decorative />
                </view>
                <text
                  class="shop-kv__edit-action"
                  role="button"
                  data-testid="shop-detail-inline-save"
                  @click="saveInlineEdit"
                >确定</text>
                <text
                  class="shop-kv__edit-action shop-kv__edit-action--ghost"
                  role="button"
                  data-testid="shop-detail-inline-cancel"
                  @click="intervalCancelInlineEdit"
                >取消</text>
              </view>
              <view
                v-else
                class="shop-kv"
                :class="{ 'shop-kv--action': canWrite }"
                role="button"
                aria-label="编辑营业时间"
                data-testid="shop-detail-fact"
                @click="canWrite ? beginInlineEdit('hours') : undefined"
              >
                <text class="shop-kv__k">营业时间</text>
                <text class="shop-kv__v" :class="{ 'shop-kv__v--muted': !selectedShop.business_hours }">
                  {{ selectedShop.business_hours || "未填写" }}
                </text>
                <text v-if="canWrite" class="shop-kv__chev" aria-hidden="true">›</text>
              </view>
              <view v-if="inlineEditField === 'address'" class="shop-kv shop-kv--editing">
                <text class="shop-kv__k">详细地址</text>
                <input
                  class="shop-kv__input"
                  :value="draft.address"
                  :maxlength="120"
                  placeholder="如：1 层 A101 铺"
                  aria-label="详细地址"
                  @input="onInlineAddressInput"
                />
                <text
                  class="shop-kv__edit-action"
                  role="button"
                  data-testid="shop-detail-inline-save"
                  @click="saveInlineEdit"
                >确定</text>
                <text
                  class="shop-kv__edit-action shop-kv__edit-action--ghost"
                  role="button"
                  data-testid="shop-detail-inline-cancel"
                  @click="intervalCancelInlineEdit"
                >取消</text>
              </view>
              <view
                v-else
                class="shop-kv"
                :class="{ 'shop-kv--action': canWrite }"
                role="button"
                aria-label="编辑详细地址"
                data-testid="shop-detail-fact"
                @click="canWrite ? beginInlineEdit('address') : undefined"
              >
                <text class="shop-kv__k">详细地址</text>
                <text class="shop-kv__v" :class="{ 'shop-kv__v--muted': !selectedShop.address }">
                  {{ selectedShop.address || "未填写" }}
                </text>
                <text v-if="canWrite" class="shop-kv__chev" aria-hidden="true">›</text>
              </view>
            </view>
            </template>
            <template v-else>
            <text class="shop-section__title">铺位信息</text>
            <view class="shop-form__grid shop-form__grid--pair">
              <AppSelectField
                v-model="draft.buildingId"
                label="所属楼栋"
                :options="buildingOptions"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
              <AppFormField
                v-model="draft.floorNo"
                label="楼层"
                required
                placeholder="地下层填写负数"
                input-type="number"
                :error="fieldErrors.floorNo || ''"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
            </view>
            <view class="shop-form__grid shop-form__grid--pair">
              <AppFormField
                v-model="draft.shopNo"
                label="商户门牌号"
                required
                :error="fieldErrors.shopNo || ''"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
              <AppFormField
                v-model="draft.areaSqm"
                label="面积（㎡）"
                required
                input-type="digit"
                :error="fieldErrors.areaSqm || ''"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
            </view>
            <text class="shop-section__title">经营信息</text>
            <view class="shop-form__grid shop-form__grid--pair">
              <AppSelectField
                v-model="draft.businessType"
                label="经营类型"
                required
                :options="SHOP_BUSINESS_OPTIONS"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
              <AppSelectField
                v-model="draft.operationStatus"
                label="经营状态"
                :options="formOperationOptions"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
            </view>
            <AppFormField
              v-model="draft.name"
              label="商铺名称"
              placeholder="如：老王便利店"
              :maxlength="80"
              :error="fieldErrors.name || ''"
              :disabled="Boolean(selectedShop && !canWrite)"
            />
            <view class="shop-form__grid shop-form__grid--pair">
              <AppFormField
                v-model="draft.contactName"
                label="联系人"
                placeholder="店主/负责人姓名"
                :maxlength="80"
                :error="fieldErrors.contactName || ''"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
              <AppFormField
                v-model="draft.contactPhone"
                label="手机号"
                placeholder="11 位手机号"
                input-type="number"
                :maxlength="11"
                :error="fieldErrors.contactPhone || ''"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
            </view>
            <label class="app-field">
              <text class="app-field__label">营业时间</text>
              <view
                class="shop-hours__trigger"
                :class="{ 'shop-hours__trigger--disabled': Boolean(selectedShop && !canWrite) }"
                role="button"
                :aria-label="draft.businessHours ? `营业时间 ${draft.businessHours}` : '选择营业时间'"
                data-testid="shop-business-hours"
                @click="!selectedShop || canWrite ? openHoursPicker() : null"
              >
                <text
                  class="shop-hours__value"
                  :class="{ 'shop-hours__value--placeholder': !draft.businessHours }"
                >
                  {{ draft.businessHours || "点击选择营业时间" }}
                </text>
                <AppIcon name="hourglass" tone="muted" :size="30" decorative />
              </view>
              <text
                v-if="fieldErrors.businessHours"
                class="app-field__message app-field__message--error"
              >
                {{ fieldErrors.businessHours }}
              </text>
            </label>
            <AppFormField
              v-model="draft.address"
              label="详细地址"
              placeholder="如：1 层 A101 铺"
              :maxlength="200"
              :error="fieldErrors.address || ''"
              :disabled="Boolean(selectedShop && !canWrite)"
            />
            <label class="shop-textarea">
              <text class="shop-textarea__label">备注</text>
              <textarea
                v-model="draft.remark"
                class="shop-textarea__control shop-textarea__control--short"
                maxlength="1000"
                placeholder="选填"
                :disabled="Boolean(selectedShop && !canWrite)"
              />
            </label>
            <text v-if="!selectedShop" class="shop-form__hint">所属楼栋选择「独立商铺」时不关联楼栋；楼层为地下层请填写负数。</text>

            <AppButton
              v-if="canWrite && selectedShop"
              :loading="submitting"
              data-testid="submit-shop"
              @click="submitShop"
            >
              保存修改
            </AppButton>
            </template>
            <template v-if="!batchMode && selectedShop && !detailEditing">
            <text class="shop-section__title">关联与凭证</text>
            <view class="shop-relations">
              <view
                class="shop-relation"
                :class="{ 'shop-relation--empty': ownerRelation.empty, 'shop-relation--disabled': !canWrite && !ownerBindings.length }"
                role="button"
                :aria-disabled="(!canWrite && !ownerBindings.length) ? 'true' : 'false'"
                data-testid="shop-card-toggle-owner"
                @click="canWrite || ownerBindings.length ? openSubjectPage('owner') : undefined"
              >
                <text class="shop-relation__label">业主信息</text>
                <text v-if="ownerBindings.length" class="shop-relation__value">{{ ownerRelation.value }}</text>
                <text v-else-if="canWrite" class="shop-relation__value">{{ ownerRelation.value }}</text>
                <text v-else class="shop-relation__value">暂无业主</text>
                <text class="shop-relation__sub">{{ ownerRelation.sub }}</text>
                <view v-if="ownerBindings.length" class="shop-relation__tags">
                  <view
                    v-for="binding in ownerBindings"
                    :key="binding.binding_id"
                    class="shop-info-row__subject-tag shop-info-row__subject-tag--owner"
                    role="button"
                    :data-testid="`shop-owner-subject-tag-${binding.subject.subject_id}`"
                    @click.stop="openSubjectPage('owner')"
                  >{{ binding.subject.display_name }}</view>
                  <text class="shop-relation__more">查看 ›</text>
                </view>
                <view v-else-if="canWrite" class="shop-relation__actions">
                  <view
                    class="shop-info-row__chip shop-info-row__chip--ghost"
                    data-testid="shop-owner-chip-bind"
                    @click.stop="openSubjectPage('owner', 'bind')"
                  >绑定已有主体</view>
                </view>
              </view>


              <view
                class="shop-relation"
                :class="{ 'shop-relation--empty': tenantRelation.empty, 'shop-relation--disabled': !canWrite && !tenantBindings.length }"
                role="button"
                :aria-disabled="(!canWrite && !tenantBindings.length) ? 'true' : 'false'"
                data-testid="shop-card-toggle-tenant"
                @click="canWrite || tenantBindings.length ? openSubjectPage('tenant') : undefined"
              >
                <text class="shop-relation__label">租户信息</text>
                <text v-if="tenantBindings.length" class="shop-relation__value">{{ tenantRelation.value }}</text>
                <text v-else-if="canWrite" class="shop-relation__value">{{ tenantRelation.value }}</text>
                <text v-else class="shop-relation__value">暂无租户</text>
                <text class="shop-relation__sub">{{ tenantRelation.sub }}</text>
                <view v-if="tenantBindings.length" class="shop-relation__tags">
                  <view
                    v-for="binding in tenantBindings"
                    :key="binding.binding_id"
                    class="shop-info-row__subject-tag shop-info-row__subject-tag--tenant"
                    role="button"
                    :data-testid="`shop-tenant-subject-tag-${binding.subject.subject_id}`"
                    @click.stop="openSubjectPage('tenant')"
                  >{{ binding.subject.display_name }}</view>
                  <text class="shop-relation__more">查看 ›</text>
                </view>
                <view v-else-if="canWrite" class="shop-relation__actions">
                  <view
                    class="shop-info-row__chip shop-info-row__chip--ghost"
                    data-testid="shop-tenant-chip-bind"
                    @click.stop="openSubjectPage('tenant', 'bind')"
                  >绑定已有主体</view>
                </view>
              </view>

              <view
                class="shop-relation"
                :class="{ 'shop-relation--empty': shopFeeEmpty, 'shop-relation--disabled': !canWriteBilling }"
                role="button"
                :aria-disabled="!canWriteBilling ? 'true' : 'false'"
                data-testid="shop-card-toggle-fee"
                @click="canWriteBilling ? openShopFee() : undefined"
              >
                <text class="shop-relation__label">商铺费</text>
                <text
                  class="shop-relation__value"
                  :class="{
                    'shop-relation__value--alert': shopFeeHasArrears,
                    'shop-relation__value--empty': !shopFeeHasArrears && shopFeeEmpty,
                  }"
                  data-testid="shop-detail-fee-value"
                >{{ shopFeeLoadFailed ? "账单读取失败，请下拉重试" : shopFeeHasArrears ? `待缴金额 ${formatMoney(shopFeeOutstandingCents)}` : "当前无待缴费用" }}</text>
                <text class="shop-relation__sub">{{ shopFeeLoadFailed ? "未能读到账单，不代表没有欠费" : shopFeeLatestBill ? `上一周期 ¥${Number(shopFeeLatestBill.amount_payable).toFixed(2)}` : "暂无历史账单" }}</text>
                <view v-if="shopFeeHasArrears && canWriteBilling" class="shop-relation__actions">
                  <view
                    class="shop-info-row__chip"
                    data-testid="shop-detail-fee-remind"
                    @click.stop="remindShopFee"
                  >去催缴</view>
                </view>
              </view>
              <view
                class="shop-relation"
                :class="{ 'shop-relation--empty': utilityRelation.empty, 'shop-relation--disabled': !canWriteUtilities }"
                role="button"
                :aria-disabled="!canWriteUtilities ? 'true' : 'false'"
                data-testid="shop-card-toggle-utility"
                @click="canWriteUtilities ? openShopUtility() : undefined"
              >
                <text class="shop-relation__label">水电费</text>
                <text class="shop-relation__value" :class="{ 'shop-relation__value--empty': utilityRelation.empty }">{{ shopUtilityLoadFailed ? "水电信息读取失败，请下拉重试" : utilityRelation.value }}</text>
                <text class="shop-relation__sub">{{ shopUtilityLoadFailed ? "未能读到表计，先不要重复登记" : utilityRelation.sub }}</text>
                <view v-if="shopUtilityMeters.length" class="shop-meter-list">
                  <view
                    v-for="meter in shopUtilityMeters"
                    :key="meter.meter_id"
                    class="shop-meter"
                    role="button"
                    :data-testid="`shop-meter-${meter.utility_type}`"
                    @click.stop="canWriteUtilities ? openShopUtility() : undefined"
                  >
                    <view class="shop-meter__copy">
                      <text class="shop-meter__title">{{ utilityTypeLabel(meter.utility_type) }} · {{ meterReadingLabel(meter) }}</text>
                      <text class="shop-meter__no">{{ meterReadingMeta(meter) }}</text>
                    </view>
                    <text class="shop-meter__action">抄表</text>
                  </view>
                </view>
              </view>
            </view>
            <view
              class="shop-archive"
              role="button"
              data-testid="shop-files-toggle"
              @click="filesOpen = !filesOpen"
            >
              <view class="shop-archive__copy">
                <text class="shop-archive__label">图片档案</text>
                <text class="shop-archive__sub">门头图 · 最多保留 {{ STOREFRONT_MAX_ACTIVE }} 张</text>
              </view>
              <text class="shop-archive__count">{{ shopFiles.length }} 张</text>
              <text class="shop-archive__chev" :class="{ 'shop-archive__chev--open': filesOpen }">›</text>
            </view>
            <ShopFilesSection
              v-if="filesOpen"
              :shop-id="selectedShop?.shop_id ?? ''"
              :items="shopFiles"
              :editable="canWrite"
              @refresh="refreshAggregate"
              @success="showPanelSuccess"
            />
            </template>
          </view>
        </scroll-view>
        <view v-if="showShopDetail && selectedShop && !detailLoading" class="shop-panel__foot shop-detail__foot">
          <AppButton
            v-if="canDelete"
            variant="danger"
            :block="false"
            :loading="deletingShop"
            :disabled="deletingShop"
            @click="deleteSelectedShop"
          >
            删除商铺
          </AppButton>
          <AppButton
            v-if="canWrite"
            :block="false"
            data-testid="shop-detail-edit"
            @click="startDetailEdit"
          >
            编辑
          </AppButton>
        </view>
        <view v-if="!selectedShop && !batchMode && canWrite && !detailLoading" class="shop-panel__foot">
          <AppButton
            :loading="submitting"
            data-testid="submit-shop"
            @click="submitShop"
          >
            创建并使用
          </AppButton>
        </view>
      </view>

      <view v-if="hoursPickerOpen" class="shop-hours">
        <view class="shop-hours__backdrop" @click="cancelHoursPicker" />
        <view class="shop-hours__panel" role="dialog" aria-label="选择营业时间">
          <view class="shop-hours__header">
            <text>选择营业时间</text>
            <text role="button" aria-label="关闭选择" @click="cancelHoursPicker">×</text>
          </view>
          <view class="shop-hours__row">
            <text class="shop-hours__label">开始时间</text>
            <picker
              mode="time"
              :value="hoursStart"
              data-testid="shop-hours-start"
              @change="hoursStart = $event.detail.value"
            >
              <view class="shop-hours__control">{{ hoursStart }}</view>
            </picker>
          </view>
          <view class="shop-hours__row">
            <text class="shop-hours__label">结束时间</text>
            <picker
              mode="time"
              :value="hoursEnd"
              data-testid="shop-hours-end"
              @change="hoursEnd = $event.detail.value"
            >
              <view class="shop-hours__control">{{ hoursEnd }}</view>
            </picker>
          </view>
          <text v-if="hoursError" class="shop-hours__error">{{ hoursError }}</text>
          <view class="shop-hours__actions">
            <AppButton variant="secondary" :block="false" @click="cancelHoursPicker">取消</AppButton>
            <AppButton :block="false" data-testid="shop-hours-confirm" @click="confirmHoursPicker">确定</AppButton>
          </view>
        </view>
      </view>
    </view>
    <!-- 需求：未开通 VIP 时保留默认内容，整页压一层蒙版虚影并给出开通入口 -->
    <VipLockedOverlay
      v-if="shopLocked"
      scene="shop"
      redirect="/pages/shop/index"
    />
  </AppPage>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;
.shop-page {
  padding-top: var(--native-navigation-top, #{$spacing-half});
}
.shop-page__community {
  margin-bottom: $spacing-1;
  padding: 0 24rpx;
}
.community-dropdown__trigger { display: inline-flex; max-width: 100%; min-height: 56rpx; padding: 4rpx 20rpx; align-items: center; justify-content: center; gap: $spacing-half; color: $color-text-primary; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.community-dropdown__name { max-width: 420rpx; overflow: hidden; font-size: $font-body; font-weight: 750; text-overflow: ellipsis; white-space: nowrap; }
.community-dropdown__panel { display: flex; margin-top: 8rpx; padding: $spacing-half; flex-direction: column; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; box-shadow: 0 16rpx 40rpx -20rpx rgba(31, 35, 41, 0.35); }
.community-dropdown__option { display: flex; min-height: 72rpx; padding: 0 $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-1; border-radius: $radius-sm; }
.community-dropdown__option--active { color: $color-primary-text; background: $color-primary-soft; }
.community-dropdown__option-name { overflow: hidden; color: $color-text-primary; font-size: $font-small; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.community-dropdown__option--active .community-dropdown__option-name { color: $color-primary-text; }
.community-dropdown__option-meta { flex: 0 0 auto; color: $color-text-muted; font-size: 20rpx; }
.community-dropdown__option--active .community-dropdown__option-meta { color: $color-primary-text; font-weight: 700; }
.shop-summary {
  display: flex;
  margin-bottom: $spacing-1;
  padding: 10rpx 18rpx;
  align-items: center;
  gap: 0;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-card-v2;
  box-shadow: $shadow-card-soft;
}
.shop-summary__item {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: baseline;
  justify-content: center;
  gap: 6rpx;
  border-right: 2rpx solid $color-border-subtle;
}
.shop-summary__item:last-child { border-right: 0; }
.shop-summary__item--alert .shop-summary__label { color: $color-warning; }
.shop-summary__label {
  overflow: hidden;
  color: $color-text-muted;
  font-size: 20rpx;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.shop-summary__value {
  color: $color-text-primary;
  font-size: 30rpx;
  font-weight: 800;
  line-height: 1.1;
}
.shop-summary__value--alert { color: $color-danger; }
.shop-card__chips {
  display: flex;
  margin-top: 10rpx;
  flex-wrap: wrap;
  gap: 8rpx;
}
.shop-chip {
  padding: 4rpx 14rpx;
  color: $color-text-secondary;
  font-size: $font-caption;
  font-weight: 650;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
}
.shop-chip--muted {
  color: $color-text-muted;
  background: transparent;
  padding-inline: 0;
}
.shop-chip--retail { color: #9a3d07; background: #fff1e6; }
.shop-chip--catering { color: #8a6410; background: #fdf3e2; }
.shop-chip--service { color: #22703e; background: #e8f6ee; }
.shop-chip--office { color: #2f5fd0; background: #eaf1ff; }
.shop-chip--warehouse,
.shop-chip--other { color: #7c6f5c; background: #f5f0eb; }
.shop-summary__unit {
  margin-left: 4rpx;
  color: $color-text-muted;
  font-size: 22rpx;
  font-weight: 600;
}
.shop-page :deep(.app-page) {
  padding-top: $spacing-half;
  background: $color-background;
}
.page-nav-header {
  display: flex;
  min-height: var(--native-navigation-height, 88rpx);
  align-items: center;
  justify-content: center;
}
.page-nav-header__title {
  overflow: hidden;
  max-width: 58%;
  color: $color-text-primary;
  font-size: 36rpx;
  font-weight: 780;
  line-height: 48rpx;
  text-align: center;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shop-search-row { display: flex; margin-top: $spacing-1; align-items: center; gap: 12rpx; }
.shop-search { display: flex; min-width: 0; height: $touch-min; flex: 1; padding: 0 20rpx; align-items: center; gap: 10rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.shop-search__input { min-width: 0; flex: 1; height: $touch-min; color: $color-text-primary; font-size: $font-small; }
.shop-search__clear { display: flex; width: $touch-min; height: $touch-min; flex: 0 0 $touch-min; align-items: center; justify-content: center; color: $color-text-muted; font-size: 34rpx; line-height: $touch-min; text-align: center; }
.shop-search__filter { position: relative; display: flex; width: $touch-min; height: $touch-min; flex: 0 0 $touch-min; align-items: center; justify-content: center; padding: 0; background: $color-surface; border: 2rpx solid $color-border; border-radius: 22rpx; }
.shop-search__filter--active { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary-border; }
.shop-search__filter-dot { position: absolute; top: 14rpx; right: 14rpx; width: 10rpx; height: 10rpx; background: $color-primary; border-radius: 50%; }
.shop-filter-bar { position: relative; display: flex; margin-top: 12rpx; gap: 12rpx; }
.shop-filter-select { display: flex; min-width: 0; min-height: $touch-min; flex: 1; padding: 0 16rpx; align-items: center; gap: 8rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.shop-filter-select--active { background: $color-primary-soft; border-color: $color-primary-border; }
.shop-filter-select__label { flex: 0 0 auto; color: $color-text-muted; font-size: 20rpx; }
.shop-filter-select__value { min-width: 0; flex: 1; overflow: hidden; color: $color-text-primary; font-size: $font-caption; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.shop-filter-menu { position: absolute; z-index: 40; top: calc(100% + 8rpx); right: 0; left: 0; overflow: hidden; padding: 8rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; box-shadow: $shadow-card-soft; }
.shop-filter-option { display: flex; min-height: $touch-min; padding: 0 16rpx; align-items: center; gap: 12rpx; color: $color-text-secondary; font-size: $font-small; border-radius: $radius-control; }
.shop-filter-option--active { color: $color-primary-text; background: $color-primary-soft; font-weight: 700; }
.shop-filter-option__count { margin-left: auto; color: $color-text-muted; font-size: $font-caption; }
.shop-toolbar__create { display: flex; min-height: $touch-min; padding: 0 18rpx; align-items: center; justify-content: center; gap: 4rpx; color: #fff; font-size: $font-caption; font-weight: 750; line-height: 36rpx; background: $color-primary; border-radius: $radius-pill; box-shadow: 0 8rpx 18rpx -12rpx rgba(234, 88, 12, 0.6); }
.shop-create-mode { display: flex; margin: 0 $spacing-2 $spacing-1-5; padding: 4rpx; gap: 4rpx; background: $color-surface-subtle; border-radius: $radius-pill; }
.shop-create-mode__item { display: flex; min-height: $touch-min; flex: 1; align-items: center; justify-content: center; color: $color-text-secondary; font-size: $font-caption; font-weight: 700; border-radius: $radius-pill; }
.shop-create-mode__item--active { color: $color-primary-text; background: $color-surface; box-shadow: $shadow-card-soft; }
.shop-list-head { display: flex; margin-top: $spacing-1; align-items: center; justify-content: space-between; }
.shop-list-head__count { color: $color-text-muted; font-size: $font-caption; }
.shop-list-head__layout { display: flex; gap: 4rpx; padding: 4rpx; background: $color-surface-subtle; border-radius: $radius-pill; }
.shop-list-head__button { display: flex; min-width: $touch-min; min-height: $touch-min; margin: 0; padding: 0 $spacing-1; align-items: center; justify-content: center; color: $color-text-muted; font-size: $font-caption; line-height: $touch-min; background: transparent; border: 0; border-radius: $radius-pill; }
.shop-list-head__button--active { color: $color-primary-text; background: $color-surface; font-weight: 750; box-shadow: $shadow-card-soft; }
.shop-toolbar { display: flex; min-height: 64rpx; padding: 8rpx 0 10rpx; align-items: center; justify-content: space-between; gap: $spacing-1; }
.shop-toolbar__meta { display: flex; min-width: 0; flex-direction: column; gap: 2rpx; }
.shop-toolbar__count { color: $color-text-secondary; font-size: 22rpx; font-weight: 700; white-space: nowrap; }
.shop-toolbar__active { overflow: hidden; max-width: 360rpx; color: $color-text-muted; font-size: 20rpx; text-overflow: ellipsis; white-space: nowrap; }
.shop-toolbar__actions { display: flex; align-items: center; gap: $spacing-1; }
.shop-toolbar__filter { display: flex; min-height: $touch-min; margin: 0; padding: 0 $spacing-2; align-items: center; justify-content: center; gap: $spacing-half; color: $color-primary-text; font-size: $font-small; font-weight: 700; line-height: 36rpx; background: $color-surface; border: 2rpx solid $color-primary-border; border-radius: $radius-pill; }
/* 原来的 /static/figma/filter.png 是一张纯色空白图，图标从来没显示出来；这里用三条递减横线画漏斗。 */
.shop-toolbar__filter-ico { display: flex; width: 26rpx; height: 24rpx; flex-direction: column; align-items: center; justify-content: center; gap: 5rpx; }
.shop-toolbar__filter-bar { height: 4rpx; background: currentColor; border-radius: 2rpx; }
.shop-toolbar__filter-bar--wide { width: 26rpx; }
.shop-toolbar__filter-bar--mid { width: 17rpx; }
.shop-toolbar__filter-bar--narrow { width: 8rpx; }
.shop-toolbar__filter--active { color: $color-text-inverse; background: $color-primary; border-color: $color-primary; }
.shop-search__filter.shop-toolbar__filter { width: $touch-min; min-width: $touch-min; height: $touch-min; min-height: $touch-min; padding: 0; gap: 0; border-radius: 22rpx; background: $color-surface; border-color: $color-border; }
.shop-search__filter.shop-toolbar__filter:hover { background: $color-surface; }
.shop-search__filter.shop-toolbar__filter--active { background: $color-primary-soft; border-color: $color-primary-border; }
.shop-search__filter.shop-toolbar__filter .shop-toolbar__filter-ico { width: 34rpx; height: 30rpx; gap: 6rpx; }
.shop-search__filter.shop-toolbar__filter .shop-toolbar__filter-bar { height: 5rpx; }
.shop-search__filter.shop-toolbar__filter .shop-toolbar__filter-bar--wide { width: 34rpx; }
.shop-search__filter.shop-toolbar__filter .shop-toolbar__filter-bar--mid { width: 22rpx; }
.shop-search__filter.shop-toolbar__filter .shop-toolbar__filter-bar--narrow { width: 10rpx; }
.shop-toolbar :deep(.app-button) { min-height: 76rpx; padding: 0 $spacing-2-5; font-size: $font-small; line-height: 36rpx; }

.shop-filter-layer { position: fixed; z-index: 998; inset: 0; display: flex; align-items: flex-end; justify-content: center; }
.shop-filter-layer__scrim { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; padding: 0; background: rgba(43, 31, 28, 0.38); border: 0; border-radius: 0; }
.shop-filter-layer__scrim::after { border: 0; }
.shop-filter-sheet { position: relative; display: flex; width: 100%; max-width: 960rpx; max-height: 78vh; padding-bottom: constant(safe-area-inset-bottom); padding-bottom: env(safe-area-inset-bottom); overflow: hidden; flex-direction: column; background: $color-surface; border-radius: $radius-sheet $radius-sheet 0 0; box-shadow: 0 -16rpx 48rpx rgba(53, 27, 22, 0.18); }
.shop-filter-sheet__grab { width: 72rpx; height: 8rpx; margin: 24rpx auto 16rpx; flex: 0 0 auto; background: $color-border; border-radius: $radius-pill; }
.shop-filter-sheet__header { display: flex; min-width: 0; padding: 8rpx $spacing-2 $spacing-1-5; align-items: center; gap: $spacing-1; }
.shop-filter-sheet__title { color: $color-text-primary; font-size: $font-title; font-weight: 700; line-height: 56rpx; }
.shop-filter-sheet__summary { min-width: 0; margin-left: auto; overflow: hidden; color: $color-text-muted; font-size: $font-caption; text-overflow: ellipsis; white-space: nowrap; }
.shop-filter-sheet__body { height: 52vh; min-height: 0; padding: 0 $spacing-2 $spacing-2; box-sizing: border-box; }
.shop-filter-sheet__label { display: block; margin-top: $spacing-2; color: $color-text-secondary; font-size: $font-small; }
.shop-filter-sheet__search { display: flex; height: 88rpx; margin-top: $spacing-1; padding: 0 $spacing-1-5; align-items: center; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.shop-filter-sheet__input { min-width: 0; flex: 1; height: 88rpx; color: $color-text-primary; font-size: $font-small; }
.shop-filter-sheet__chips { display: flex; margin-top: $spacing-1; flex-wrap: wrap; gap: $spacing-1; }
.shop-filter-chip { display: inline-flex; min-height: $touch-min; margin: 0; padding: 0 $spacing-1-5; align-items: center; justify-content: center; color: $color-text-secondary; font-size: $font-caption; line-height: 36rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-pill; }
.shop-filter-chip::after { border: 0; }
.shop-filter-chip--active { color: $color-primary-text; font-weight: 650; background: $color-primary-soft; border-color: $color-primary-border; }
.shop-filter-sheet__footer { display: flex; flex: 0 0 auto; padding: $spacing-1-5 $spacing-2 $spacing-2; gap: $spacing-1-5; background: $color-surface; border-top: 2rpx solid $color-border-subtle; }
.shop-filter-sheet__footer :deep(.app-button) { min-height: 88rpx; }
.shop-filter-sheet__footer :deep(.app-button--secondary) { flex: 0 0 224rpx; }
.shop-filter-sheet__footer :deep(.app-button--primary) { flex: 1; }
.shop-filter-empty { margin-top: $spacing-2; color: $color-text-secondary; font-size: $font-small; text-align: center; }
.shop-filter-status { margin-top: $spacing-1; }
.shop-notice { margin-top: $spacing-2; }

.shop-list-wrap { position: relative; padding-bottom: 140rpx; }
.shop-groups { display: flex; flex-direction: column; gap: 18rpx; }
.shop-groups--locked { filter: saturate(0.6); }
.shop-group { display: flex; flex-direction: column; gap: 8rpx; }
.shop-group__head { position: sticky; top: 0; z-index: 2; display: flex; padding: 6rpx 2rpx; align-items: center; justify-content: space-between; gap: 10rpx; background: $color-background; }
.shop-group__title { display: flex; min-width: 0; align-items: center; gap: 8rpx; color: $color-text-primary; font-size: 24rpx; font-weight: 800; }
.shop-group__title::before { content: ""; width: 8rpx; height: 8rpx; flex: 0 0 auto; background: $color-primary; border-radius: 3rpx; }
.shop-group__floor { color: $color-text-muted; font-size: 20rpx; font-weight: 600; }
.shop-group__meta { flex: 0 0 auto; color: $color-text-muted; font-size: 20rpx; }
.shop-group__vacant { color: $color-warning; font-weight: 650; }
.shop-list--compact { display: flex; flex-direction: column; gap: 8rpx; }
.shop-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10rpx; }
.shop-tile { display: flex; min-height: 154rpx; padding: 14rpx 12rpx; flex-direction: column; justify-content: space-between; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; box-shadow: 0 8rpx 22rpx -18rpx rgba(53, 27, 22, 0.24); }
.shop-tile--pressed { opacity: 0.82; }
.shop-tile--alert { background: linear-gradient(150deg, #fff8f0, #fff1e4); border-color: $color-warning-soft; }
.shop-tile__top { display: flex; align-items: flex-start; justify-content: space-between; gap: 6rpx; }
.shop-tile__no { overflow: hidden; color: $color-text-primary; font-size: 30rpx; font-weight: 850; line-height: 1.1; text-overflow: ellipsis; white-space: nowrap; }
.shop-tile__dot { width: 12rpx; height: 12rpx; margin-top: 4rpx; flex: 0 0 auto; border-radius: 50%; }
.shop-tile__dot--vacant { background: $color-text-faint; }
.shop-tile__dot--leased { background: $color-success; }
.shop-tile__dot--self_operated { background: $color-info; }
.shop-tile__dot--renovating { background: $color-warning; }
.shop-tile__dot--unverified { background: $color-text-muted; }
.shop-tile__meta { display: block; margin-top: 6rpx; overflow: hidden; color: $color-text-muted; font-size: 19rpx; line-height: 1.3; text-overflow: ellipsis; white-space: nowrap; }
.shop-tile__foot { display: flex; margin-top: 8rpx; align-items: center; justify-content: space-between; gap: 4rpx; }
.shop-tile__status { color: $color-text-secondary; font-size: 19rpx; font-weight: 650; }
.shop-tile__alert { color: $color-warning; font-size: 18rpx; font-weight: 750; }
.shop-list-wrap--locked { min-height: 420rpx; }
.shop-meter-list { display: flex; margin-top: $spacing-1; flex-direction: column; gap: $spacing-1; }

.shop-meter { display: flex; min-height: 96rpx; padding: $spacing-1; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-control; }
.shop-meter__copy { min-width: 0; flex: 1 1 auto; }
/* 与楼栋户号弹层一致的「抄表」动作位 */
.shop-meter__action { flex: 0 0 auto; color: $color-primary-text; font-size: $font-caption; font-weight: 750; }

.shop-meter__title { display: block; color: $color-text-primary; font-size: $font-small; font-weight: 750; }



.shop-meter__no { display: block; margin-top: 4rpx; color: $color-text-muted; font-size: $font-caption; }

.shop-row {
  display: flex;
  padding: $spacing-1-5;
  align-items: center;
  gap: $spacing-1-5;
  background: $color-surface;
  border-radius: $radius-card-v2;
  box-shadow: $shadow-card-soft;
}

.shop-row--pressed { opacity: 0.86; }

.shop-row__copy { min-width: 0; flex: 1 1 auto; }

.shop-row__top { display: flex; align-items: center; gap: $spacing-1; }

.shop-row__no { color: $color-text-primary; font-size: $font-body-large; font-weight: 800; }

.shop-row__meta { display: block; margin-top: 4rpx; color: $color-text-secondary; font-size: $font-caption; }

.shop-row__call {
  display: flex;
  width: 64rpx;
  height: 64rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: $color-primary;
  font-size: 30rpx;
  background: $color-primary-soft;
  border-radius: 50%;
}

.shop-row__arrow { flex: 0 0 auto; color: $color-text-faint; font-size: 32rpx; line-height: 1; }

.shop-card { overflow: hidden; background: $color-surface; border: 0; border-radius: $radius-card-v2; box-shadow: $shadow-card-soft; }
.shop-card__photo { position: relative; display: flex; overflow: hidden; width: 100%; height: 220rpx; align-items: center; justify-content: center; color: #fff; }
.shop-card__photo-image { position: absolute; inset: 0; width: 100%; height: 100%; }
.shop-card__photo--retail { background: linear-gradient(135deg, #ea580c, #c2410c); }
.shop-card__photo--catering { background: linear-gradient(135deg, #e0a020, #b07c10); }
.shop-card__photo--service { background: linear-gradient(135deg, #3f8f6f, #2f6f55); }
.shop-card__photo--office,
.shop-card__photo--warehouse,
.shop-card__photo--other { background: linear-gradient(135deg, #e0a020, #b07c10); }
.shop-card__photo-badge { position: absolute; top: 14rpx; right: 14rpx; padding: 4rpx 14rpx; color: rgba(255, 255, 255, 0.95); font-size: $font-caption; background: rgba(20, 33, 61, 0.32); border-radius: $radius-pill; }
.shop-card__photo-title { position: absolute; bottom: 14rpx; left: 16rpx; max-width: 78%; overflow: hidden; font-size: $font-body-large; font-weight: 700; letter-spacing: 2rpx; text-overflow: ellipsis; white-space: nowrap; text-shadow: 0 2rpx 8rpx rgba(20, 33, 61, 0.3); }
.shop-card__body { padding: $spacing-2; }
.shop-card__heading { display: flex; align-items: center; justify-content: space-between; gap: $spacing-1; }
.shop-card__title { min-width: 0; overflow: hidden; font-size: $font-body-large; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
.shop-card__location { margin-top: 8rpx; color: $color-text-secondary; font-size: $font-small; }
.shop-card__contact { display: flex; margin-top: 12rpx; flex-wrap: wrap; gap: $spacing-1; color: $color-text-secondary; font-size: $font-small; }
.shop-card__line { margin-top: 6rpx; color: $color-text-secondary; font-size: $font-small; }
.shop-card__actions { display: flex; margin-top: $spacing-2; gap: $spacing-1; }
.shop-card__btn { display: inline-flex; min-height: 64rpx; margin: 0; padding: 0 $spacing-2; align-items: center; justify-content: center; gap: $spacing-half; color: $color-text-secondary; font-size: $font-small; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-control; }
.shop-card__btn::after { border: 0; }
.shop-card__btn:active { opacity: 0.8; }
.shop-card__btn--primary { color: $color-primary-text; border-color: $color-primary-border; }
.shop-card__btn--call { color: $color-primary-text; border-color: $color-primary-border; }
.shop-row__status { flex: 0 0 auto; padding: 2rpx 16rpx; color: $color-text-secondary; font-size: $font-caption; font-weight: 650; background: $color-tag-neutral; border-radius: $radius-pill; }
.shop-row__status--self_operated { color: $color-success; background: $color-success-soft; }
.shop-row__status--leased { color: $color-info; background: $color-info-soft; }
.shop-row__status--vacant,
.shop-row__status--unverified { color: $color-text-secondary; background: $color-surface-warm; }
.shop-row__status--renovating { color: $color-warning; background: $color-warning-soft; }
.shop-row--compact {
  min-height: 112rpx;
  padding: 12rpx 14rpx;
  gap: 12rpx;
  align-items: center;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: 18rpx;
  box-shadow: none;
}
.shop-row--alert {
  background: linear-gradient(90deg, #fff8f0 0%, $color-surface 78%);
  border-color: $color-warning-soft;
}
.shop-row__no-block { display: flex; width: 116rpx; flex: 0 0 116rpx; flex-direction: column; gap: 2rpx; }
.shop-row--compact .shop-row__no { overflow: hidden; font-size: 32rpx; font-weight: 850; line-height: 1.1; text-overflow: ellipsis; white-space: nowrap; }
.shop-row__kind { color: $color-text-muted; font-size: 19rpx; font-weight: 600; }
.shop-row--compact .shop-row__copy { gap: 2rpx; }
.shop-row--compact .shop-row__top { gap: 8rpx; }
.shop-row--compact .shop-row__meta { margin-top: 0; overflow: hidden; color: $color-text-primary; font-size: 22rpx; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.shop-row__alert { flex: 0 0 auto; color: $color-warning; font-size: 19rpx; font-weight: 750; }
.shop-row__sub { display: block; margin-top: 3rpx; overflow: hidden; color: $color-text-muted; font-size: 20rpx; line-height: 1.35; text-overflow: ellipsis; white-space: nowrap; }
.shop-row__end { display: flex; flex: 0 0 auto; align-items: center; gap: 4rpx; }
.shop-row--compact .shop-row__status { padding: 4rpx 10rpx; font-size: 18rpx; }
.shop-row--compact .shop-row__arrow { font-size: 28rpx; }
.shop-more { margin-top: $spacing-2; }

.resident-assets { display: flex; flex-direction: column; gap: $spacing-2; }
.resident-asset-card { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-2; background: $color-surface; border: 2rpx solid $color-border-subtle; border-radius: $radius-card; }
.resident-asset-card__heading { display: flex; align-items: flex-start; justify-content: space-between; gap: $spacing-2; }
.resident-asset-card__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: $spacing-half; }
.resident-asset-card__title { color: $color-text-primary; font-size: $font-body-large; font-weight: 750; }
.resident-asset-card__meta { color: $color-text-muted; font-size: $font-caption; line-height: 34rpx; }
.resident-asset-card__aside { display: flex; flex: 0 0 auto; align-items: flex-end; flex-direction: column; gap: $spacing-half; text-align: right; }
.resident-asset-card__relation { color: $color-primary-text; font-size: $font-caption; font-weight: 700; }
.resident-asset-card__secondary { color: $color-text-muted; font-size: $font-caption; }
.resident-asset-card__facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); overflow: hidden; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.resident-asset-card__facts > view { display: flex; min-width: 0; padding: $spacing-1-5; flex-direction: column; gap: $spacing-half; }
.resident-asset-card__facts > view + view { border-left: 2rpx solid $color-border-subtle; }
.resident-asset-card__facts text:first-child { color: $color-text-muted; font-size: $font-caption; }
.resident-asset-card__facts text:last-child { color: $color-text-primary; font-size: $font-small; font-weight: 700; }

.shop-panel-layer { position: fixed; z-index: 999; inset: 0; display: flex; align-items: flex-end; justify-content: center; }
.shop-panel-layer__scrim { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; background: rgba(53, 27, 22, 0.45); border: 0; border-radius: 0; }
.shop-panel-layer__scrim::after { border: 0; }
.shop-panel { position: relative; display: flex; width: 100%; max-width: 960rpx; height: 70vh; height: 70dvh; max-height: 1200rpx; padding-bottom: constant(safe-area-inset-bottom); padding-bottom: env(safe-area-inset-bottom); overflow: hidden; flex-direction: column; background: $color-background; border: 2rpx solid $color-border; border-radius: $radius-sheet $radius-sheet 0 0; box-shadow: 0 -16rpx 48rpx rgba(53, 27, 22, 0.18); }
.shop-panel--create { height: 92vh; height: 92dvh; max-height: none; padding-bottom: 0; }
.shop-panel--detail { height: 86vh; height: 86dvh; max-height: none; background: $color-surface; }
.shop-panel__grab { width: 72rpx; height: 8rpx; margin: 24rpx auto 0; flex: 0 0 auto; background: $color-border; border-radius: $radius-pill; }
.shop-panel__header--detail { align-items: flex-start; padding-top: $spacing-1; background: $color-surface; border-bottom: 0; border-radius: 0; }
.shop-panel__header--edit { padding-left: 96rpx; }
.shop-panel__heading { min-width: 0; flex: 1; }
.shop-detail__title { font-size: 40rpx; font-weight: 750; line-height: 52rpx; }
.shop-detail__meta { display: flex; min-width: 0; margin-top: 12rpx; flex-wrap: wrap; align-items: center; gap: 12rpx; }
.shop-detail__pill { display: inline-flex; height: 44rpx; padding: 0 16rpx; align-items: center; color: $color-text-secondary; font-size: $font-caption; font-weight: 650; line-height: 1; background: $color-surface-warm; border-radius: 12rpx; }
.shop-detail__pill--outline { background: $color-surface; border: 2rpx solid $color-border; }
.shop-detail__pill--success { color: $color-success; background: $color-success-soft; }
.shop-detail__pill--info { color: $color-info; background: $color-info-soft; }
.shop-detail__pill--warning { color: $color-warning; background: $color-warning-soft; }
.shop-detail__pill--neutral { color: $color-text-secondary; background: $color-surface-warm; }
.shop-detail__place { min-width: 0; color: $color-text-muted; font-size: 22rpx; line-height: 32rpx; }
.shop-section__title { display: block; margin-top: $spacing-2; color: $color-text-primary; font-size: $font-small; font-weight: 750; }

.shop-detail__facts { display: flex; flex-direction: column; }
.shop-kv { display: flex; align-items: baseline; gap: $spacing-1-5; padding: 14rpx 0; }
/* 详情行的值是「未填写」时这里就是补充入口：整行可点，进编辑表单改。 */
.shop-kv--action { border-radius: $radius-sm; }
.shop-kv--action:active { background: $color-surface-subtle; }
.shop-kv__chev { flex: 0 0 auto; color: $color-text-faint; font-size: $font-body; line-height: 1.2; }
/* 就地编辑：行内直接变输入框 */
.shop-kv--editing { align-items: center; gap: $spacing-1; }
/* 联系人要同时改姓名和手机号，一行塞不下：本行改成竖排小表单 */
.shop-kv--stacked { display: flex; padding: 16rpx 0; flex-direction: column; align-items: stretch; gap: 10rpx; }
/* 竖排时 flex-basis 作用在高度上：.shop-kv__k 的 168rpx 会让「联系人」底下空出一大块 */
.shop-kv--stacked .shop-kv__k { flex: 0 0 auto; }
.shop-kv__stack-field { display: flex; align-items: center; gap: $spacing-1; }
.shop-kv__stack-label { flex: 0 0 96rpx; color: $color-text-muted; font-size: $font-caption; }
/* 确定/取消占输入框下面单独一行：贴着输入框才看得出是「这一行的操作」 */
.shop-kv__stack-actions { display: flex; margin-top: 4rpx; justify-content: flex-end; gap: $spacing-1; }
.shop-kv__action-btn { display: flex; min-height: 76rpx; padding: 0 32rpx; align-items: center; justify-content: center; color: $color-text-secondary; font-size: $font-small; font-weight: 650; line-height: 1; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-sm; }
.shop-kv__action-btn--primary { color: #fff; background: $color-primary; border-color: $color-primary; font-weight: 700; }
.shop-kv__input { min-width: 0; height: 72rpx; padding: 0 16rpx; flex: 1; box-sizing: border-box; color: $color-text-primary; font-size: $font-body; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-sm; }
.shop-kv__edit-action { flex: 0 0 auto; padding: 0 8rpx; color: $color-primary-text; font-size: $font-small; font-weight: 700; line-height: 72rpx; }
.shop-kv__edit-action--ghost { color: $color-text-secondary; font-weight: 550; }
.shop-kv__trigger { min-width: 0; flex: 1; }
.shop-kv__k { flex: 0 0 168rpx; color: $color-text-muted; font-size: $font-small; }
.shop-kv__v { min-width: 0; flex: 1; color: $color-text-primary; font-size: $font-body; }
.shop-kv__v--muted { color: $color-text-faint; }
.shop-detail__divider { height: 2rpx; margin: $spacing-1-5 0; background: $color-border-subtle; }
.shop-detail .shop-relations, .shop-panel--detail .shop-relations { margin-top: 0; }
.shop-archive { display: flex; min-height: 112rpx; margin-top: $spacing-2; padding: $spacing-1-5 $spacing-2; align-items: center; gap: $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.shop-archive__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 4rpx; }
.shop-archive__label { color: $color-text-primary; font-size: $font-body; font-weight: 650; }
.shop-archive__sub { color: $color-text-muted; font-size: $font-caption; }
.shop-archive__count { flex: 0 0 auto; color: $color-text-secondary; font-size: $font-body; }
.shop-archive__chev { flex: 0 0 auto; color: $color-text-faint; font-size: 40rpx; line-height: 1; transform: rotate(0deg); }
.shop-archive__chev--open { transform: rotate(90deg); }
.shop-detail__foot { display: flex; gap: $spacing-1-5; background: $color-surface; border-top: 2rpx solid $color-border-subtle; }
.shop-detail__foot :deep(.app-button--danger) { flex: 0 0 236rpx; }
.shop-detail__foot :deep(.app-button--primary) { flex: 1; }
.shop-panel__header { display: flex; min-height: 112rpx; padding: $spacing-2; align-items: center; justify-content: space-between; gap: $spacing-2; background: $color-surface; border-bottom: 2rpx solid $color-border; border-radius: $radius-sheet $radius-sheet 0 0; }
.shop-panel__header > view { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.shop-panel__title { font-size: 36rpx; font-weight: 750; line-height: 48rpx; }
.shop-panel__subtitle { color: $color-text-secondary; font-size: $font-caption; }
.shop-panel__close { display: flex; width: $touch-min; min-width: $touch-min; height: $touch-min; margin: 0; padding: 0; align-items: center; justify-content: center; background: transparent; border: 0; border-radius: $radius-control; }
.shop-panel__close::after { border: 0; }
.shop-panel__close:active { background: $color-primary-soft; }
.shop-panel__header--form { position: relative; justify-content: center; background: $color-surface; border-bottom-color: $color-border-subtle; }
.shop-panel__header--form > view:nth-child(2) { flex: 1; align-items: center; }
.shop-panel__back { position: absolute; left: 8rpx; z-index: 1; display: flex; width: 88rpx; height: 88rpx; align-items: center; justify-content: center; transform: rotate(180deg); }
.shop-panel__close-icon { width: 36rpx; height: 36rpx; }
.shop-panel__foot { flex: 0 0 auto; padding: $spacing-2 $spacing-2 calc(#{$spacing-2} + constant(safe-area-inset-bottom)); padding: $spacing-2 $spacing-2 calc(#{$spacing-2} + env(safe-area-inset-bottom)); background: linear-gradient(180deg, rgba(255, 248, 243, 0) 0%, $color-background 28%); }
.shop-panel__loading { min-height: 320rpx; padding: $spacing-5 $spacing-2; color: $color-text-secondary; font-size: $font-small; text-align: center; }
.shop-panel__body { height: 0; min-height: 0; flex: 1; }
.shop-form { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-2; }
.batch-reuse {
  display: flex;
  padding: $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.batch-reuse__text { color: $color-text-secondary; font-size: $font-caption; line-height: 32rpx; }

.batch-reuse__hint { flex: 0 0 auto; color: $color-text-muted; font-size: $font-micro; }

.batch-mode { display: flex; padding: 6rpx; gap: 6rpx; background: $color-surface-muted; border-radius: $radius-control; }

.batch-mode__item { flex: 1 1 0; padding: 14rpx 0; color: $color-text-secondary; font-size: $font-caption; font-weight: 650; text-align: center; border-radius: $radius-pill; }

.batch-mode__item--on { color: #fff; background: $color-primary; }

.batch-range__preview {
  padding: $spacing-1-5;
  color: $color-primary-text;
  font-size: $font-caption;
  line-height: 34rpx;
  background: $color-primary-soft;
  border-radius: $radius-control;
}

.batch-range__title { display: block; color: $color-text-primary; font-size: $font-small; font-weight: 700; }

.batch-range__hint { display: block; color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }

.batch-row { display: flex; padding: $spacing-1-5; flex-direction: column; gap: $spacing-1-5; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.batch-row__heading { display: flex; align-items: center; justify-content: space-between; color: $color-text-primary; font-size: $font-small; font-weight: 700; }
.batch-row__remove {
  display: flex;
  flex: 0 0 auto;
  min-width: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: center;
  color: $color-error;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 36rpx;
}
.batch-row__remove--disabled { color: $color-text-muted; pointer-events: none; }
.shop-form__grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: $spacing-2; }
.shop-form__grid--pair { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.shop-form__grid--locate { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); }
.shop-form__hint { color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }
.shop-textarea { display: flex; flex-direction: column; gap: $spacing-1; }
.shop-textarea__label { color: $color-text-primary; font-size: $font-body; font-weight: 600; }
.shop-textarea__control { width: 100%; min-height: 176rpx; padding: $spacing-1-5; color: $color-text-primary; font-size: $font-body; line-height: 42rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; }
.shop-textarea__control:focus { border-color: $color-primary; box-shadow: $shadow-focus; }
.shop-textarea__control[disabled] { color: $color-text-muted; background: $color-surface-subtle; }
.shop-textarea__control--short { min-height: 128rpx; }
.shop-lifecycle { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.shop-lifecycle__title { font-size: 36rpx; font-weight: 700; line-height: 48rpx; }
.shop-lifecycle__actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; }

.shop-hours__trigger { display: flex; width: 100%; min-height: 44px; padding: 0 $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; cursor: pointer; }
.shop-hours__trigger--disabled { color: $color-text-muted; background: $color-surface-subtle; cursor: not-allowed; }
.shop-hours__value { overflow: hidden; color: $color-text-primary; text-overflow: ellipsis; white-space: nowrap; }
.shop-hours__value--placeholder { color: $color-text-muted; }

/* 业主与租户并排；商铺费与水电费信息更长，各占整行 */
.shop-relations { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; margin-top: $spacing-2; }
.shop-relations > .shop-relation:nth-child(n + 3) { grid-column: 1 / -1; min-height: 0; }
.shop-relation { display: flex; min-width: 0; min-height: 168rpx; padding: $spacing-1-5; flex-direction: column; gap: 6rpx; background: $color-surface-subtle; border: 2rpx solid $color-border; border-radius: $radius-card; }
.shop-relation--empty { background: $color-surface-warm; }
.shop-relation--disabled { opacity: 0.45; pointer-events: none; }
.shop-relation__label { color: $color-text-secondary; font-size: $font-caption; font-weight: 700; letter-spacing: 0.04em; }
.shop-relation__value { overflow: hidden; color: $color-text-primary; font-size: $font-body; font-weight: 700; line-height: 40rpx; text-overflow: ellipsis; white-space: nowrap; }
.shop-relation__value--empty { color: $color-primary-text; }
/* 待缴金额位数多时不许被省略号吃掉，宁可折行。 */
.shop-relation__value--alert { overflow: visible; color: $color-error; font-size: $font-title-small; text-overflow: clip; white-space: normal; }
.shop-relation__sub { color: $color-text-secondary; font-size: $font-caption; line-height: 32rpx; }
.shop-relation__tags, .shop-relation__actions { display: flex; min-width: 0; flex-wrap: wrap; gap: $spacing-half; }
.shop-relation__more { color: $color-primary-text; font-size: $font-caption; font-weight: 700; line-height: 36rpx; }
.shop-archive { display: flex; min-height: 112rpx; margin-top: $spacing-2; padding: $spacing-1-5 $spacing-2; align-items: center; gap: $spacing-1-5; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-card; }
.shop-archive__copy { display: flex; min-width: 0; flex: 1; flex-direction: column; gap: 4rpx; }
.shop-archive__label { color: $color-text-primary; font-size: $font-body; font-weight: 650; }
.shop-archive__sub { color: $color-text-muted; font-size: $font-caption; }
.shop-archive__count { flex: 0 0 auto; color: $color-text-secondary; font-size: $font-body; }
.shop-archive__chev { flex: 0 0 auto; color: $color-text-faint; font-size: 40rpx; line-height: 1; transform: rotate(0deg); }
.shop-archive__chev--open { transform: rotate(90deg); }
.shop-detail__foot { display: flex; gap: $spacing-1-5; background: $color-surface; border-top: 2rpx solid $color-border-subtle; }
.shop-detail__foot :deep(.app-button--danger) { flex: 0 0 236rpx; }
.shop-detail__foot :deep(.app-button--primary) { flex: 1; }
.shop-panel__header { display: flex; min-height: 112rpx; padding: $spacing-2; align-items: center; justify-content: space-between; gap: $spacing-2; background: $color-surface; border-bottom: 2rpx solid $color-border; border-radius: $radius-sheet $radius-sheet 0 0; }
.shop-panel__header > view { display: flex; min-width: 0; flex-direction: column; gap: $spacing-half; }
.shop-panel__title { font-size: 36rpx; font-weight: 750; line-height: 48rpx; }
.shop-panel__subtitle { color: $color-text-secondary; font-size: $font-caption; }
.shop-panel__close { display: flex; width: $touch-min; min-width: $touch-min; height: $touch-min; margin: 0; padding: 0; align-items: center; justify-content: center; background: transparent; border: 0; border-radius: $radius-control; }
.shop-panel__close::after { border: 0; }
.shop-panel__close:active { background: $color-primary-soft; }
.shop-panel__header--form { position: relative; justify-content: center; background: $color-surface; border-bottom-color: $color-border-subtle; }
.shop-panel__header--form > view:nth-child(2) { flex: 1; align-items: center; }
.shop-panel__back { position: absolute; left: 8rpx; z-index: 1; display: flex; width: 88rpx; height: 88rpx; align-items: center; justify-content: center; transform: rotate(180deg); }
.shop-panel__close-icon { width: 36rpx; height: 36rpx; }
.shop-panel__foot { flex: 0 0 auto; padding: $spacing-2 $spacing-2 calc(#{$spacing-2} + constant(safe-area-inset-bottom)); padding: $spacing-2 $spacing-2 calc(#{$spacing-2} + env(safe-area-inset-bottom)); background: linear-gradient(180deg, rgba(255, 248, 243, 0) 0%, $color-background 28%); }
.shop-panel__loading { min-height: 320rpx; padding: $spacing-5 $spacing-2; color: $color-text-secondary; font-size: $font-small; text-align: center; }
.shop-panel__body { height: 0; min-height: 0; flex: 1; }
.shop-form { display: flex; padding: $spacing-2; flex-direction: column; gap: $spacing-2; }
.batch-reuse {
  display: flex;
  padding: $spacing-1-5;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  background: $color-surface-muted;
  border-radius: $radius-control;
}

.batch-reuse__text { color: $color-text-secondary; font-size: $font-caption; line-height: 32rpx; }

.batch-reuse__hint { flex: 0 0 auto; color: $color-text-muted; font-size: $font-micro; }

.batch-mode { display: flex; padding: 6rpx; gap: 6rpx; background: $color-surface-muted; border-radius: $radius-control; }

.batch-mode__item { flex: 1 1 0; padding: 14rpx 0; color: $color-text-secondary; font-size: $font-caption; font-weight: 650; text-align: center; border-radius: $radius-pill; }

.batch-mode__item--on { color: #fff; background: $color-primary; }

.batch-range__preview {
  padding: $spacing-1-5;
  color: $color-primary-text;
  font-size: $font-caption;
  line-height: 34rpx;
  background: $color-primary-soft;
  border-radius: $radius-control;
}

.batch-range__title { display: block; color: $color-text-primary; font-size: $font-small; font-weight: 700; }

.batch-range__hint { display: block; color: $color-text-muted; font-size: $font-caption; line-height: 32rpx; }

.batch-row { display: flex; padding: $spacing-1-5; flex-direction: column; gap: $spacing-1-5; background: $color-surface-subtle; border: 2rpx solid $color-border-subtle; border-radius: $radius-control; }
.batch-row__heading { display: flex; align-items: center; justify-content: space-between; color: $color-text-primary; font-size: $font-small; font-weight: 700; }
.batch-row__remove {
  display: flex;
  flex: 0 0 auto;
  min-width: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0 $spacing-1;
  align-items: center;
  justify-content: center;
  color: $color-error;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 36rpx;
}
.batch-row__remove--disabled { color: $color-text-muted; pointer-events: none; }
.shop-form__grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: $spacing-2; }
.shop-form__grid--pair { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.shop-form__grid--locate { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); }
.shop-form__hint { color: $color-text-secondary; font-size: $font-caption; line-height: 34rpx; }
.shop-textarea { display: flex; flex-direction: column; gap: $spacing-1; }
.shop-textarea__label { color: $color-text-primary; font-size: $font-body; font-weight: 600; }
.shop-textarea__control { width: 100%; min-height: 176rpx; padding: $spacing-1-5; color: $color-text-primary; font-size: $font-body; line-height: 42rpx; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; }
.shop-textarea__control:focus { border-color: $color-primary; box-shadow: $shadow-focus; }
.shop-textarea__control[disabled] { color: $color-text-muted; background: $color-surface-subtle; }
.shop-textarea__control--short { min-height: 128rpx; }
.shop-lifecycle { display: flex; padding-top: $spacing-2; flex-direction: column; gap: $spacing-1-5; border-top: 2rpx solid $color-border; }
.shop-lifecycle__title { font-size: 36rpx; font-weight: 700; line-height: 48rpx; }
.shop-lifecycle__actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: $spacing-1-5; }

.shop-hours__trigger { display: flex; width: 100%; min-height: 44px; padding: 0 $spacing-1-5; align-items: center; justify-content: space-between; gap: $spacing-1; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; cursor: pointer; }
.shop-hours__trigger--disabled { color: $color-text-muted; background: $color-surface-subtle; cursor: not-allowed; }
.shop-hours__value { overflow: hidden; color: $color-text-primary; text-overflow: ellipsis; white-space: nowrap; }
.shop-hours__value--placeholder { color: $color-text-muted; }

/* 住户信息：一段一卡，人按行排；商铺费与水电费各一段一卡 */
.shop-section__head { display: flex; margin-top: $spacing-2; align-items: baseline; gap: 6rpx; }
.shop-section__head .shop-section__title { margin-top: 0; }
.shop-section__count { color: $color-text-muted; font-size: $font-caption; font-weight: 600; }
/* 只读行只是不可进入子页；拨号键对只读账号也要能用，所以不能用 pointer-events 一刀切 */

.shop-info-row__subject-tag { padding: 4rpx 12rpx; font-size: $font-caption; font-weight: 700; line-height: 30rpx; border: 1rpx solid transparent; border-radius: $radius-pill; }
.shop-info-row__subject-tag--owner { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary-border; }
.shop-info-row__subject-tag--tenant { color: $color-success; background: $color-success-soft; border-color: rgba(25, 135, 84, 0.22); }
.shop-info-row__action { flex: 0 0 auto; color: $color-primary-text; font-size: $font-small; font-weight: 700; line-height: 36rpx; }
.shop-info-row__chip {
  position: relative;
  display: flex;
  min-height: $spacing-3-5;
  margin: 0;
  padding: 0 20rpx;
  align-items: center;
  justify-content: center;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  line-height: 32rpx;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
  border-radius: $radius-pill;
}
.shop-info-row__chip--ghost { background: transparent; border-color: transparent; }
.shop-info-row__chip::after { position: absolute; inset: -16rpx -6rpx; content: ""; }

.shop-hours { position: absolute; z-index: 1000; inset: 0; display: flex; align-items: center; justify-content: center; }
.shop-hours__backdrop { position: absolute; inset: 0; background: rgba(31, 41, 51, 0.24); }
.shop-hours__panel { position: relative; display: flex; width: 100%; max-width: 640rpx; margin: 0 24rpx; padding: $spacing-2; flex-direction: column; gap: $spacing-2; background: #fff; border-radius: $radius-card; box-shadow: 0 12rpx 36rpx rgba(31, 41, 51, 0.14); }
.shop-hours__header { display: flex; align-items: center; justify-content: space-between; color: $color-text-primary; font-size: $font-body-large; font-weight: 700; }
.shop-hours__header > text[role="button"] { padding: 0 $spacing-1; color: $color-text-secondary; font-size: $font-body-large; }
.shop-hours__row { display: flex; align-items: center; justify-content: space-between; gap: $spacing-2; }
.shop-hours__label { color: $color-text-primary; font-size: $font-body; font-weight: 600; }
.shop-hours__control { min-width: 200rpx; padding: $spacing-1 $spacing-2; color: $color-text-primary; font-size: $font-body; text-align: center; background: $color-surface; border: 2rpx solid $color-border; border-radius: $radius-input; }
.shop-hours__error { color: $color-error; font-size: $font-small; line-height: 36rpx; }
.shop-hours__actions { display: flex; justify-content: flex-end; gap: $spacing-1-5; }

.shop-hours__actions { display: flex; justify-content: flex-end; gap: $spacing-1-5; }

/* 商铺侧登记表计：与户号侧同一套字段，只是入口收进详情面板 */

@media (max-width: 600px) {
  .shop-toolbar { flex-direction: row; }
  .shop-toolbar__actions { width: auto; display: flex; }
  .shop-form__grid:not(.shop-form__grid--pair):not(.shop-form__grid--locate) { grid-template-columns: 1fr; }
  .shop-panel:not(.shop-panel--create) { height: 92vh; max-height: none; }
  .shop-hours__trigger { min-height: 104rpx; }
}

@media (max-width: 360px) {
  .shop-lifecycle__actions { grid-template-columns: 1fr; }
  .shop-card__actions { flex-direction: column; }
  .shop-card__btn { flex: 1; }
  .resident-asset-card__heading { flex-direction: column; }
  .resident-asset-card__aside { align-items: flex-start; text-align: left; }
  .resident-asset-card__facts { grid-template-columns: 1fr; }
  .resident-asset-card__facts > view + view { border-top: 2rpx solid $color-border-subtle; border-left: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .shop-card, .shop-panel__close { transition: none; }
}
</style>
