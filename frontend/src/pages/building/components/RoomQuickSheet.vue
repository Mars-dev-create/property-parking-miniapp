<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { ApiClientError } from "@/api/response";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import ClassOptionSheet from "@/components/people/ClassOptionSheet.vue";
import { appConfig } from "@/config/env";
import {
  applyPendingToRoomDetail,
  CUSTOMER_NATURE_OPTIONS,
  CUSTOMER_TYPE_OPTIONS,
  customerNatureColor,
  customerTypeColor,
  formatPhoneForDisplay,
  livingStatusLabel,
  pendingRoomEditHasChanges,
  roomSheetIdentity,
} from "@/pages/building/model";
import {
  deleteRoom,
  getRoom,
  listRoomPropertyFeeYears,
  listRoomSubjects,
  updateRoom,
  type CustomerType,
  type RoomDetailData,
  type RoomPropertyFeeYearData,
  type RoomSubjectBindingData,
} from "@/services/buildings";
import { listRoomBills, type PropertyBillData } from "@/services/billing";
import {
  meterReadingMetaText,
  meterReadingText,
} from "@/domain/utilities/readings";
import { getPreviewRoomDetail, shouldUsePreviewData } from "@/preview/demo-data";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { useRoomPendingEditsStore } from "@/stores/room-pending-edits";
import {
  listRoomUtilityMeters,
  listRoomUtilityRecords,
  type UtilityMeterData,
  type UtilityRecordData,
  type UtilityType,
} from "@/services/utilities";

const props = defineProps<{
  roomId: string;
  editable: boolean;
  feeEditable: boolean;
  utilityEditable: boolean;
  reloadToken?: number;
}>();

const emit = defineEmits<{
  close: [];
  classified: [];
  deleted: [];
}>();

async function handleDeleteRoom() {
  const current = room.value;
  if (!current) return;
  const confirmed = await new Promise<boolean>((resolve) => {
    uni.showModal({
      title: "删除户号",
      content: `确认删除 ${current.display_name}？删除后不可恢复；有账单、住户、车辆、水电表或预存记录的户号会被拒绝。`,
      confirmText: "删除",
      confirmColor: "#dc2626",
      success: (result) => resolve(result.confirm),
      fail: () => resolve(false),
    });
  });
  if (!confirmed) return;
  try {
    await deleteRoom(current.room_id, { version: current.version });
    uni.showToast({ title: "户号已删除", icon: "success" });
    emit("deleted");
  } catch (error) {
    uni.showToast({ title: errorText(error, "户号删除失败，请稍后重试"), icon: "none" });
  }
}

const pendingStore = useRoomPendingEditsStore();
const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const previewMode = computed(() =>
  shouldUsePreviewData({
    developmentPreview: sessionStore.developmentPreview,
    authenticated: sessionStore.isAuthenticated,
    guestBrowseEnabled: appConfig.guestBrowseEnabled,
  }),
);

const room = ref<RoomDetailData | null>(null);
const loading = ref(true);
const errorMessage = ref("");
const owners = ref<RoomSubjectBindingData[]>([]);
const tenants = ref<RoomSubjectBindingData[]>([]);
const feeYears = ref<RoomPropertyFeeYearData[]>([]);
const bills = ref<PropertyBillData[]>([]);
const meters = ref<UtilityMeterData[]>([]);
const utilityRecords = ref<UtilityRecordData[]>([]);
const picker = ref<"nature" | "type" | null>(null);
const classificationSaving = ref(false);
const classificationError = ref("");
const roomNoEditing = ref(false);
const roomNoDraft = ref("");
const roomNoSaving = ref(false);
const contractPreviewOpen = ref(false);

const identity = computed(() => roomSheetIdentity(room.value));
const statusTone = computed(() => {
  const status = room.value?.living_status;
  if (status === "rented" || status === "awaiting_rental") return "rent";
  if (status === "vacant" || status === "unknown" || status === "undelivered") return "idle";
  if (status === "renovating") return "alert";
  return "live";
});
const activeBills = computed(() => bills.value.filter((bill) => bill.status !== "void"));
const outstandingAmount = computed(() =>
  activeBills.value.reduce((sum, bill) => sum + Math.max(Number(bill.outstanding_amount) || 0, 0), 0),
);
const hasArrears = computed(() => outstandingAmount.value > 0);
const activeMeters = computed(() => meters.value.filter((item) => item.status === "active"));

/** 欠费标签与它的危险色判断必须同源，避免两处字面量再次写歪。 */
const ARREARS_TAG = "欠费";

/** 折叠时只放 3 个，其余折进 +N；展开后整排横向滑动，不再把弹层顶部撑高。 */
const COLLAPSED_TAG_LIMIT = 3;

const tagsExpanded = ref(false);

const allIdentityTags = computed(() => {
  const tags = [
    // 欠费是这张卡最该被看到的信息，优先级高于居住状态与标签。
    hasArrears.value ? ARREARS_TAG : "",
    ...((room.value?.room_tags ?? []).filter(Boolean)),
  ].filter(Boolean);
  return [...new Set(tags)];
});
const identityTags = computed(() =>
  tagsExpanded.value ? allIdentityTags.value : allIdentityTags.value.slice(0, COLLAPSED_TAG_LIMIT),
);
const hiddenTagCount = computed(() =>
  Math.max(allIdentityTags.value.length - COLLAPSED_TAG_LIMIT, 0),
);

type SheetTagChip = {
  label: string;
  classes: Record<string, boolean>;
  style: Record<string, string> | undefined;
  action: (() => void) | undefined;
};

const identityTagChips = computed<SheetTagChip[]>(() =>
  identityTags.value.map((tag, index) => ({
    label: tag,
    classes: {
      "room-quick-sheet__class--danger": tag === ARREARS_TAG,
      "room-quick-sheet__class--primary": index === 0,
    },
    style: undefined,
    action: undefined,
  })),
);
const canEditClassification = computed(
  () => props.editable && room.value?.status === "active",
);
const customerNatureLabel = computed(() =>
  room.value?.customer_nature_score == null
    ? ""
    : (CUSTOMER_NATURE_OPTIONS.find(
        (option) => option.value === room.value?.customer_nature_score,
      )?.label ?? ""),
);
const customerTypeLabel = computed(() =>
  room.value?.customer_type
    ? (CUSTOMER_TYPE_OPTIONS.find((option) => option.value === room.value?.customer_type)?.label ?? "")
    : "",
);
const natureChipStyle = computed(() => classificationChipStyle(customerNatureColor(room.value?.customer_nature_score)));
const typeChipStyle = computed(() => classificationChipStyle(customerTypeColor(room.value?.customer_type)));
const classificationOptions = computed(() =>
  picker.value === "nature" ? CUSTOMER_NATURE_OPTIONS : CUSTOMER_TYPE_OPTIONS,
);
const latestFeeBill = computed(() =>
  [...activeBills.value].sort(
    (left, right) =>
      right.billing_year - left.billing_year ||
      String(right.billing_period_end).localeCompare(String(left.billing_period_end)),
  )[0] ?? null,
);

function applyRoom(nextRoom: RoomDetailData) {
  room.value = nextRoom;
}

function subjectPhones(item: RoomSubjectBindingData): string[] {
  return [
    ...new Set(
      item.subject.contacts
        .map((contact) => formatPhoneForDisplay(contact.full_value ?? contact.display_value))
        .filter(Boolean),
    ),
  ];
}

function rawSubjectPhone(item: RoomSubjectBindingData): string {
  return item.subject.contacts.find((contact) => contact.is_primary)?.full_value
    ?? item.subject.contacts.find((contact) => contact.contact_type === "phone")?.full_value
    ?? item.subject.contacts[0]?.display_value
    ?? "";
}

function maskedPhone(value: string): string {
  const normalized = formatPhoneForDisplay(value);
  if (!normalized) return "未登记手机号";
  if (scopeStore.hasPermission("subject.phone.read")) return normalized;
  const digits = normalized.replace(/\D/g, "");
  return digits.length >= 7 ? `${digits.slice(0, 3)}****${digits.slice(-4)}` : normalized;
}

function subjectInitial(item: RoomSubjectBindingData): string {
  return item.subject.display_name.trim().slice(0, 1) || "户";
}

function subjectRoleLabel(item: RoomSubjectBindingData): string {
  return item.relation_type === "tenant" ? "租户" : "业主";
}

function subjectPhone(item: RoomSubjectBindingData): string {
  return maskedPhone(rawSubjectPhone(item));
}

function meterReading(meter: UtilityMeterData): string {
  return meterReadingText(meter, utilityRecords.value);
}

function meterMeta(meter: UtilityMeterData): string {
  return meterReadingMetaText(meter, utilityRecords.value);
}

function meterLabel(type: UtilityType): string {
  return type === "water" ? "水表" : "电表";
}

function openContractPreview() {
  contractPreviewOpen.value = true;
}

function closeContractPreview() {
  contractPreviewOpen.value = false;
}

function callSubject(item: RoomSubjectBindingData) {
  const phone = rawSubjectPhone(item);
  if (!phone) {
    uni.showToast({ title: "该住户未登记手机号", icon: "none" });
    return;
  }
  uni.makePhoneCall({ phoneNumber: phone });
}

function openFeeAction() {
  if (!room.value) return;
  if (!hasArrears.value) {
    openPage("/pages/building-extra/room-fee/index");
    return;
  }
  uni.showModal({
    title: "确认催缴",
    content: `当前待缴 ¥${outstandingAmount.value.toFixed(2)}，进入物业费详情后可登记缴费。`,
    confirmText: "去催缴",
    success: ({ confirm }) => {
      if (confirm) openPage("/pages/building-extra/room-fee/index");
    },
  });
}


function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function openUtilityPage(type: UtilityType | "") {
  const path = "/pages/building-extra/room-utility/index";
  openPage(type ? `${path}?utility_type=${type}` : path);
}

function openPage(path: string) {
  const currentRoomId = room.value?.room_id;
  if (!currentRoomId) {
    uni.showToast({ title: "户号信息尚未加载完成", icon: "none" });
    return;
  }
  const separator = path.includes("?") ? "&" : "?";
  const url = `${path}${separator}room_id=${encodeURIComponent(currentRoomId)}`;
  uni.navigateTo({
    url,
    fail: (error) => {
      console.error("[room-quick-sheet] navigateTo failed", url, error);
      uni.redirectTo({
        url,
        fail: () => {
          uni.showToast({ title: "页面打开失败，请重新编译小程序", icon: "none" });
        },
      });
    },
  });
}

function classificationChipStyle(color: string | null): Record<string, string> | undefined {
  if (!color || !/^#[0-9a-fA-F]{6}$/.test(color)) return undefined;
  const red = Number.parseInt(color.slice(1, 3), 16);
  const green = Number.parseInt(color.slice(3, 5), 16);
  const blue = Number.parseInt(color.slice(5, 7), 16);
  return {
    color,
    background: `rgba(${red}, ${green}, ${blue}, 0.14)`,
    borderColor: color,
  };
}

function beginRoomNoEdit() {
  if (!room.value || !canEditClassification.value || roomNoSaving.value) return;
  roomNoDraft.value = room.value.room_no;
  roomNoEditing.value = true;
}

function onRoomNoInput(event: Event) {
  const detail = (event as unknown as { detail?: { value?: string } }).detail;
  roomNoDraft.value = detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? "";
}

async function saveRoomNo() {
  if (!room.value || !canEditClassification.value || roomNoSaving.value) return;
  const current = room.value;
  const next = roomNoDraft.value.trim();
  if (!next || next.length > 16) {
    uni.showToast({ title: "户号需为 1 到 16 个字", icon: "none" });
    return;
  }
  if (next === current.room_no) {
    roomNoEditing.value = false;
    return;
  }
  roomNoSaving.value = true;
  try {
    if (previewMode.value) {
      applyRoom({ ...current, room_no: next });
      pendingStore.queue({ roomId: current.room_id, version: current.version, room_no: next });
    } else {
      applyRoom(await updateRoom(current.room_id, { version: current.version, room_no: next }));
    }
    roomNoEditing.value = false;
    emit("classified");
    uni.showToast({ title: "户号已保存", icon: "success" });
  } catch (error) {
    uni.showToast({ title: errorText(error, "户号保存失败，请稍后重试"), icon: "none" });
  } finally {
    roomNoSaving.value = false;
  }
}

function openClassification(kind: "nature" | "type") {
  if (!room.value || classificationSaving.value) return;
  if (!canEditClassification.value) {
    uni.showToast({ title: "当前不能修改客户分类", icon: "none" });
    return;
  }
  classificationError.value = "";
  picker.value = kind;
}

function forgetPendingClassification(roomId: string) {
  const pending = pendingStore.get(roomId);
  if (!pending || (pending.customer_nature_score === undefined && pending.customer_type === undefined)) {
    return;
  }
  const next = { ...pending };
  delete next.customer_nature_score;
  delete next.customer_type;
  if (pendingRoomEditHasChanges(next)) pendingStore.replace(next);
  else pendingStore.drop(roomId);
}

async function saveClassification(value: number | CustomerType) {
  if (!room.value || !picker.value || !canEditClassification.value || classificationSaving.value) return;
  const current = room.value;
  const field = picker.value === "nature" ? "customer_nature_score" : "customer_type";
  classificationSaving.value = true;
  classificationError.value = "";
  try {
    if (previewMode.value) {
      applyRoom(
        field === "customer_nature_score"
          ? { ...current, customer_nature_score: value as number }
          : { ...current, customer_type: value as CustomerType },
      );
      pendingStore.queue(
        field === "customer_nature_score"
          ? { roomId: current.room_id, version: current.version, customer_nature_score: value as number }
          : { roomId: current.room_id, version: current.version, customer_type: value as CustomerType },
      );
    } else {
      const saved = await updateRoom(current.room_id, {
        version: current.version,
        [field]: value,
      });
      applyRoom(saved);
      forgetPendingClassification(current.room_id);
    }
    picker.value = null;
    emit("classified");
    uni.showToast({ title: "分类已保存", icon: "success" });
  } catch (error) {
    classificationError.value = errorText(error, "分类保存失败，请稍后重试");
  } finally {
    classificationSaving.value = false;
  }
}

/** 选择面板是通用组件，值类型是 string | number，这里收窄回本页的两类值。 */
function onClassSelected(value: string | number) {
  void saveClassification(value as number | CustomerType);
}

/** 连点或下拉刷新会并发触发 load；用序号丢弃迟到响应，否则旧快照会覆盖新数据。 */
let loadVersion = 0;

async function load() {
  if (!props.roomId) return;
  const requestVersion = ++loadVersion;
  loading.value = true;
  errorMessage.value = "";
  roomNoEditing.value = false;
  try {
    if (previewMode.value) {
      const previewRoom = getPreviewRoomDetail(props.roomId);
      if (!previewRoom) {
        errorMessage.value = "演示户号不存在";
        return;
      }
      applyRoom(applyPendingToRoomDetail(previewRoom, pendingStore.get(props.roomId)));
      owners.value = [];
      tenants.value = [];
      feeYears.value = [];
      bills.value = [];
      meters.value = [];
      utilityRecords.value = [];
      return;
    }
    const [nextRoom, subjects, years, meterList, billList, utilityRecordList] = await Promise.all([
      getRoom(props.roomId),
      listRoomSubjects(props.roomId, props.editable),
      listRoomPropertyFeeYears(props.roomId),
      listRoomUtilityMeters(props.roomId),
      listRoomBills(props.roomId),
      listRoomUtilityRecords(props.roomId),
    ]);
    if (requestVersion !== loadVersion) return;
    applyRoom(applyPendingToRoomDetail(nextRoom, pendingStore.get(props.roomId)));
    owners.value = subjects.items.filter(
      (item) =>
        item.status === "active" &&
        (item.relation_type === "primary_owner" || item.relation_type === "co_owner"),
    );
    tenants.value = subjects.items.filter(
      (item) => item.status === "active" && item.relation_type === "tenant",
    );
    feeYears.value = years.items;
    bills.value = billList.items;
    meters.value = meterList.items;
    utilityRecords.value = utilityRecordList.items;
  } catch (error) {
    if (requestVersion !== loadVersion) return;
    room.value = null;
    owners.value = [];
    tenants.value = [];
    feeYears.value = [];
    bills.value = [];
    meters.value = [];
    utilityRecords.value = [];
    errorMessage.value = errorText(error, "户号信息加载失败，请稍后重试");
  } finally {
    if (requestVersion === loadVersion) loading.value = false;
  }
}

watch(
  () => [props.roomId, props.reloadToken] as const,
  () => {
    void load();
  },
  { immediate: true },
);
</script>

<template>
  <view class="room-quick-sheet" role="dialog" aria-modal="true" aria-label="户号信息">
    <view class="room-quick-sheet__backdrop" @click="emit('close')" @touchmove.stop />
    <view class="room-quick-sheet__panel">
      <view class="room-quick-sheet__handle" aria-hidden="true" />
      <view class="room-quick-sheet__header" @touchmove.stop>
        <view class="room-quick-sheet__identity" data-testid="room-sheet-identity">
          <view class="room-quick-sheet__title-row">
            <text class="room-quick-sheet__building-name">{{ identity.buildingName }}</text>
            <text v-if="identity.roomNo || roomNoEditing" class="room-quick-sheet__title-sep">·</text>
            <input
              v-if="roomNoEditing"
              class="room-quick-sheet__room-input"
              :value="roomNoDraft"
              maxlength="16"
              aria-label="户号"
              @input="onRoomNoInput"
            />
            <text v-else-if="identity.roomNo" class="room-quick-sheet__room-no">{{ identity.roomNo }}</text>
            <view
              v-if="roomNoEditing"
              class="room-quick-sheet__room-confirm"
              role="button"
              aria-label="确认户号"
              data-testid="room-sheet-room-no-confirm"
              @click="saveRoomNo"
            >✓</view>
            <view
              v-else-if="canEditClassification"
              class="room-quick-sheet__room-edit"
              role="button"
              aria-label="修改户号"
              data-testid="room-sheet-room-no-edit"
              @click="beginRoomNoEdit"
            >✎</view>
            <text
              v-if="room?.living_status"
              class="room-quick-sheet__status-chip"
              :class="`room-quick-sheet__status-chip--${statusTone}`"
            >{{ livingStatusLabel(room.living_status) }}</text>
          </view>
          <view v-if="room" class="room-quick-sheet__meta-row">
            <view class="room-quick-sheet__classes">
              <view
                class="room-quick-sheet__class-chip"
                :class="{ 'room-quick-sheet__class-chip--empty': !customerTypeLabel }"
                :style="typeChipStyle"
                role="button"
                aria-label="切换客户类型"
                data-testid="room-quick-sheet-type"
                @click="openClassification('type')"
              >{{ customerTypeLabel || "客户类型" }}</view>
              <view
                class="room-quick-sheet__class-chip"
                :class="{ 'room-quick-sheet__class-chip--empty': !customerNatureLabel }"
                :style="natureChipStyle"
                role="button"
                aria-label="切换客户性质"
                data-testid="room-quick-sheet-nature"
                @click="openClassification('nature')"
              >{{ customerNatureLabel || "客户性质" }}</view>
            </view>
          </view>
          <view v-if="room" class="room-quick-sheet__modern-tags" data-testid="room-sheet-tags">
            <template v-if="!tagsExpanded">
              <view v-for="chip in identityTagChips" :key="chip.label" class="room-quick-sheet__class" :class="chip.classes" :style="chip.style" @click="chip.action?.()">{{ chip.label }}</view>
              <view
                v-if="hiddenTagCount"
                class="room-quick-sheet__class room-quick-sheet__class--muted room-quick-sheet__class--more"
                role="button"
                :aria-label="`展开其余 ${hiddenTagCount} 个标签`"
                data-testid="room-sheet-tags-more"
                @click="tagsExpanded = true"
              >+{{ hiddenTagCount }}</view>
            </template>
            <template v-else>
              <scroll-view class="room-quick-sheet__tag-scroll" scroll-x :show-scrollbar="false">
                <view class="room-quick-sheet__tag-track">
                  <view v-for="chip in identityTagChips" :key="chip.label" class="room-quick-sheet__class" :class="chip.classes" :style="chip.style" @click="chip.action?.()">{{ chip.label }}</view>
                </view>
              </scroll-view>
              <view
                class="room-quick-sheet__class room-quick-sheet__class--muted room-quick-sheet__class--more"
                role="button"
                aria-label="收起标签"
                data-testid="room-sheet-tags-less"
                @click="tagsExpanded = false"
              >收起</view>
            </template>
          </view>
        </view>
        <view class="room-quick-sheet__close" role="button" aria-label="关闭户号信息" @click="emit('close')">
          <image class="room-quick-sheet__close-icon" src="/static/figma/close.png" mode="aspectFit" />
        </view>
      </view>

      <view class="room-quick-sheet__content" data-testid="room-sheet-content">
        <AppStatePanel
          v-if="loading"
          kind="loading"
          title="正在读取户号"
          description=""
        />
        <AppNotice v-else-if="errorMessage" tone="error" title="加载失败" :description="errorMessage" />
        <template v-else-if="room">
          <AppNotice
            v-if="classificationError"
            tone="error"
            title="分类保存失败"
            :description="classificationError"
          />
          <view class="room-quick-sheet__modern-content">
            <view class="room-quick-sheet__section">
              <view class="room-quick-sheet__section-title">住户信息</view>
              <view class="room-quick-sheet__people">
                <view v-for="item in owners" :key="item.binding_id" class="room-quick-sheet__person" data-testid="room-sheet-add-owner" role="button" @click="openPage('/pages/building-extra/room-resident/index')">
                  <view class="room-quick-sheet__avatar">{{ subjectInitial(item) }}</view>
                  <view class="room-quick-sheet__person-copy"><view class="room-quick-sheet__person-title"><text class="room-quick-sheet__role">业主</text><text class="room-quick-sheet__person-name">{{ item.subject.display_name || '未登记' }}</text></view><text class="room-quick-sheet__person-phone">{{ subjectPhone(item) }}</text></view>
                  <view class="room-quick-sheet__call" role="button" aria-label="拨打电话" @click.stop="callSubject(item)">☎</view>
                </view>
                <view v-for="item in tenants" :key="item.binding_id" class="room-quick-sheet__person" data-testid="room-sheet-add-tenant" role="button" @click="openPage('/pages/building-extra/room-resident/index')">
                  <view class="room-quick-sheet__avatar room-quick-sheet__avatar--tenant">{{ subjectInitial(item) }}</view>
                  <view class="room-quick-sheet__person-copy"><view class="room-quick-sheet__person-title"><text class="room-quick-sheet__role room-quick-sheet__role--tenant">租户</text><text class="room-quick-sheet__person-name">{{ item.subject.display_name || '未登记' }}</text></view><view class="room-quick-sheet__person-phone-line"><text class="room-quick-sheet__person-phone">{{ subjectPhone(item) }}<text v-if="item.ended_at"> · 租期至 {{ item.ended_at.slice(0, 10) }}</text></text><text class="room-quick-sheet__contract-link" role="button" @click.stop="openContractPreview">查看租赁合同</text></view></view>
                  <view class="room-quick-sheet__call" role="button" aria-label="拨打电话" @click.stop="callSubject(item)">☎</view>
                </view>
                <view
                  v-if="!owners.length && !tenants.length"
                  class="room-quick-sheet__row"
                  data-testid="room-sheet-resident-empty"
                  role="button"
                  @tap.stop="openPage('/pages/building-extra/room-resident/index')"
                >
                  <view class="room-quick-sheet__row-copy">
                    <text class="room-quick-sheet__row-title">住户信息未登记</text>
                    <text class="room-quick-sheet__row-meta">点击添加业主或租户</text>
                  </view>
                </view>
              </view>
            </view>

            <view class="room-quick-sheet__section">
              <view class="room-quick-sheet__section-heading"><text class="room-quick-sheet__section-title">物业费</text></view>
              <view
                class="room-quick-sheet__row"
                data-testid="room-sheet-fee-row"
                role="button"
                @click="openPage('/pages/building-extra/room-fee/index')"
              >
                <view class="room-quick-sheet__row-copy">
                  <text v-if="hasArrears" class="room-quick-sheet__row-title room-quick-sheet__row-title--alert">待缴金额 ¥{{ outstandingAmount.toFixed(2) }}</text>
                  <text v-else class="room-quick-sheet__row-title">当前无待缴费用</text>
                  <text v-if="latestFeeBill" class="room-quick-sheet__row-meta">上一周期 ¥{{ Number(latestFeeBill.amount_payable).toFixed(2) }}</text>
                  <text v-else class="room-quick-sheet__row-meta">暂无历史账单</text>
                </view>
                <text v-if="hasArrears" class="room-quick-sheet__row-action" role="button" @click.stop="openFeeAction">去催缴</text>
              </view>
            </view>

            <view class="room-quick-sheet__section">
              <view class="room-quick-sheet__section-heading"><text class="room-quick-sheet__section-title">水电费</text></view>
              <view v-if="activeMeters.length" class="room-quick-sheet__meters"><view v-for="meter in activeMeters" :key="meter.meter_id" class="room-quick-sheet__meter" role="button" @click="openUtilityPage(meter.utility_type)"><view class="room-quick-sheet__meter-copy"><text class="room-quick-sheet__meter-title">{{ meterLabel(meter.utility_type) }} · {{ meterReading(meter) }}</text><text class="room-quick-sheet__meter-number">{{ meterMeta(meter) }}</text></view><text class="room-quick-sheet__meter-action">抄表</text></view></view>
              <view
                v-else
                class="room-quick-sheet__row"
                data-testid="room-sheet-utility-empty"
                role="button"
                @click="openUtilityPage('')"
              >
                <view class="room-quick-sheet__row-copy">
                  <text class="room-quick-sheet__row-title">水电费未登记</text>
                  <text class="room-quick-sheet__row-meta">点击登记水表或电表</text>
                </view>
              </view>
            </view>

            <button
              v-if="editable && room && room.status === 'active'"
              class="room-quick-sheet__delete"
              @click="handleDeleteRoom"
            >删除户号</button>
          </view>
        </template>
      </view>
    </view>
    <view v-if="contractPreviewOpen" class="room-quick-sheet__contract-modal" role="dialog" aria-modal="true">
      <view class="room-quick-sheet__contract-backdrop" @click="closeContractPreview" />
      <view class="room-quick-sheet__contract-panel"><view class="room-quick-sheet__contract-title"><text>租赁合同</text><text @click="closeContractPreview">×</text></view><view class="room-quick-sheet__contract-empty">暂无已上传的合同图片或 PDF</view><text class="room-quick-sheet__contract-note">合同入口已保留，接入文件服务后可直接预览。</text></view>
    </view>
    <ClassOptionSheet
      v-if="picker && room"
      :title="picker === 'nature' ? '选择客户性质' : '选择客户类型'"
      :mark="picker === 'type' ? 'badge' : 'dot'"
      :options="classificationOptions"
      :selected="picker === 'nature' ? room.customer_nature_score : room.customer_type"
      @select="onClassSelected"
      @close="picker = null"
    />
  </view>
</template>

<style scoped lang="scss">
.room-quick-sheet {
  position: fixed;
  z-index: 1000;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}
.room-quick-sheet__backdrop { position: absolute; top: 0; right: 0; bottom: 0; left: 0; background: rgba(20, 33, 61, .36); }
.room-quick-sheet__panel {
  position: relative;
  z-index: 1;
  display: flex;
  width: 100%;
  max-height: 78vh;
  flex: 0 0 auto;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border-radius: 32rpx 32rpx 0 0;
  box-shadow: 0 -16rpx 64rpx rgba(20, 33, 61, .2);
}
.room-quick-sheet__handle { width: 72rpx; height: 8rpx; margin: 20rpx auto 8rpx; background: #edd9ce; border-radius: 999rpx; }
.room-quick-sheet__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16rpx;
  padding: 16rpx 32rpx 24rpx;
  border-bottom: 2rpx solid #f0ddd3;
}
.room-quick-sheet__identity { display: flex; min-width: 0; flex: 1 1 auto; flex-direction: column; gap: 6rpx; }
.room-quick-sheet__title-row { display: flex; min-width: 0; align-items: center; flex-wrap: wrap; gap: 12rpx; }
.room-quick-sheet__building-name,
.room-quick-sheet__room-no,
.room-quick-sheet__title-sep { color: #351b16; font-size: 40rpx; font-weight: 800; line-height: 60rpx; }
.room-quick-sheet__building-name,
.room-quick-sheet__room-no { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.room-quick-sheet__room-edit,
.room-quick-sheet__room-confirm {
  display: flex;
  width: 48rpx;
  height: 48rpx;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: #5b8def;
  font-size: 26rpx;
  line-height: 1;
  background: #eef4ff;
  border-radius: 12rpx;
}
.room-quick-sheet__room-confirm { color: #fff; background: #7eb6e6; border-radius: 50%; }
.room-quick-sheet__room-input {
  width: 148rpx;
  height: 52rpx;
  padding: 0 12rpx;
  color: #351b16;
  font-size: 32rpx;
  font-weight: 800;
  background: #fff;
  border: 2rpx solid #d7e3f2;
  border-radius: 10rpx;
}
/* 第二行只放分类胶囊：客户类型 + 客户性质 */
.room-quick-sheet__meta-row { display: flex; margin-top: 10rpx; align-items: center; flex-wrap: wrap; gap: 12rpx; }
.room-quick-sheet__meta { min-width: 0; color: #8b6d64; font-size: 22rpx; line-height: 33rpx; }
/* 分类胶囊与居住状态同排；颜色由客户类型/性质色表内联给 */
.room-quick-sheet__class-chip {
  display: inline-flex;
  padding: 6rpx 18rpx;
  align-items: center;
  color: #6e625d;
  font-size: 22rpx;
  font-weight: 700;
  line-height: 33rpx;
  background: #fff;
  border: 2rpx solid #edd9ce;
  border-radius: 999rpx;
}
.room-quick-sheet__class-chip--empty { color: #c9c3be; }
.room-quick-sheet__modern-tags { display: flex; flex-wrap: wrap; gap: 8rpx; margin-top: 10rpx; }
.room-quick-sheet__modern-tags .room-quick-sheet__class { min-height: 40rpx; padding: 0 14rpx; border-radius: 999rpx; }
.room-quick-sheet__modern-tags .room-quick-sheet__class--primary { color: #345fa6; background: #f2f7ff; border-color: #bcd0ef; }
.room-quick-sheet__modern-tags .room-quick-sheet__class--danger { color: #bd3c35; background: #fff0ef; border-color: #efb7b2; }
.room-quick-sheet__modern-tags .room-quick-sheet__class--muted { color: #777; background: #f6f5f3; border-color: #ddd9d5; }
/* +N / 收起是可点的开关，给它 44px 触控高并加一点强调，别混在同排标签里看不出来。 */
.room-quick-sheet__modern-tags .room-quick-sheet__class--more { min-height: 44rpx; font-weight: 700; }
/* 展开态：让标签自己横向滚，收起钉在右边，否则滚过去才点得到。 */
.room-quick-sheet__tag-scroll { flex: 1; min-width: 0; margin-top: 2rpx; }
.room-quick-sheet__tag-track { display: flex; flex-wrap: nowrap; gap: 8rpx; padding: 2rpx 8rpx 4rpx 0; }
.room-quick-sheet__tag-track .room-quick-sheet__class { flex: 0 0 auto; min-height: 44rpx; padding: 0 14rpx; border-radius: 999rpx; }
.room-quick-sheet__tag-track .room-quick-sheet__class--primary { color: #345fa6; background: #f2f7ff; border-color: #bcd0ef; }
.room-quick-sheet__tag-track .room-quick-sheet__class--danger { color: #bd3c35; background: #fff0ef; border-color: #efb7b2; }
.room-quick-sheet__tag-track .room-quick-sheet__class--muted { color: #777; background: #f6f5f3; border-color: #ddd9d5; }
.room-quick-sheet__tag-track .room-quick-sheet__class--more { font-weight: 700; }
.room-quick-sheet__classes { display: flex; flex-wrap: wrap; gap: 12rpx; }
.room-quick-sheet__class {
  display: inline-flex;
  height: 44rpx;
  padding: 0 16rpx;
  align-items: center;
  color: #6e625d;
  font-size: 22rpx;
  font-weight: 600;
  background: #fff;
  border: 2rpx solid #edd9ce;
  border-radius: 12rpx;
}
.room-quick-sheet__class--empty { color: #c9c3be; }
.room-quick-sheet__status-chip {
  display: inline-flex;
  padding: 6rpx 18rpx;
  align-items: center;
  border: 2rpx solid transparent;
  border-radius: 999rpx;
  font-size: 22rpx;
  font-weight: 700;
  line-height: 33rpx;
}
.room-quick-sheet__status-chip--live { color: #13783a; background: #e8f6ee; border-color: #b7e2ca; }
.room-quick-sheet__status-chip--rent { color: #2f6bff; background: #eaf1ff; border-color: #bfd3ff; }
.room-quick-sheet__status-chip--idle { color: #6e625d; background: #f5f0eb; border-color: #ddd5ca; }
.room-quick-sheet__status-chip--alert { color: #c9363d; background: #fdecec; border-color: #f7c7c9; }
/* 关闭按钮命中区 88rpx（414px 视口下约 48.6px，满足 44px 触控下限）：
 * 图标视觉尺寸不变，用负边距抵消放大后的位移，避免顶栏被撑高。 */
.room-quick-sheet__close { display: flex; width: 88rpx; min-width: 88rpx; height: 88rpx; min-height: 88rpx; margin: -24rpx -24rpx -24rpx 0; flex: 0 0 auto; align-items: center; justify-content: center; }
.room-quick-sheet__close-icon { width: 40rpx; height: 40rpx; }
.room-quick-sheet__content {
  min-height: 0;
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 24rpx 32rpx calc(48rpx + constant(safe-area-inset-bottom));
  padding: 24rpx 32rpx calc(48rpx + env(safe-area-inset-bottom));
}
.room-quick-sheet__grid { display: flex; flex-wrap: wrap; gap: 16rpx; }
.room-quick-sheet__modern-content { display: flex; flex-direction: column; gap: 8rpx; }
.room-quick-sheet__section { margin-bottom: 24rpx; }
.room-quick-sheet__section-title { color: #171717; font-size: 30rpx; font-weight: 800; line-height: 44rpx; }
.room-quick-sheet__section-heading { display: flex; align-items: center; justify-content: space-between; gap: 16rpx; margin-bottom: 12rpx; }
.room-quick-sheet__contract-link { color: #2f71bf; font-size: 23rpx; }
.room-quick-sheet__section-meta { color: #77716c; font-size: 22rpx; }
.room-quick-sheet__people { display: flex; flex-direction: column; gap: 12rpx; margin-top: 12rpx; }
.room-quick-sheet__person { display: flex; min-height: 112rpx; padding: 18rpx; align-items: center; gap: 14rpx; background: #fffaf5; border: 2rpx solid #ead9c9; border-radius: 18rpx; }
.room-quick-sheet__avatar { display: flex; width: 62rpx; height: 62rpx; flex: 0 0 auto; align-items: center; justify-content: center; color: #9c581f; font-size: 28rpx; font-weight: 800; background: #fce6d0; border-radius: 50%; }
.room-quick-sheet__avatar--tenant { color: #466f9c; background: #e5eefb; }
.room-quick-sheet__person-copy { min-width: 0; flex: 1 1 auto; }
.room-quick-sheet__person-title { display: flex; align-items: center; gap: 10rpx; }
.room-quick-sheet__role { color: #a75d24; font-size: 24rpx; font-weight: 800; }
.room-quick-sheet__role--tenant { color: #355b8c; }
.room-quick-sheet__person-name { color: #1b1b1b; font-size: 28rpx; font-weight: 700; }
.room-quick-sheet__person-phone { color: #6a6662; font-size: 23rpx; }
/* 合同入口与电话同一行，放在电话右边 */
.room-quick-sheet__person-phone-line { display: flex; margin-top: 7rpx; align-items: center; flex-wrap: wrap; gap: 16rpx; }
.room-quick-sheet__call { display: flex; width: 52rpx; height: 52rpx; flex: 0 0 auto; align-items: center; justify-content: center; color: #a75d24; font-size: 28rpx; border: 2rpx solid #d9c0a8; border-radius: 50%; }
.room-quick-sheet__row { box-sizing: border-box; display: flex; min-height: 126rpx; margin-top: 12rpx; padding: 20rpx; align-items: center; justify-content: space-between; gap: 18rpx; border: 2rpx solid #e1ddd8; border-radius: 18rpx; }
.room-quick-sheet__row-copy { min-width: 0; flex: 1 1 auto; }
.room-quick-sheet__row-title { display: block; color: #202020; font-size: 27rpx; font-weight: 700; }
.room-quick-sheet__row-title--alert { color: #c33c35; font-size: 29rpx; font-weight: 800; }
.room-quick-sheet__row-meta { display: block; margin-top: 7rpx; color: #77716c; font-size: 22rpx; }
.room-quick-sheet__row-action { flex: 0 0 auto; padding: 15rpx 22rpx; color: #fff; font-size: 23rpx; font-weight: 800; background: #dc6c2f; border-radius: 999rpx; }
.room-quick-sheet__meters { margin-top: 12rpx; }
.room-quick-sheet__meter { box-sizing: border-box; display: flex; min-height: 126rpx; margin-top: 12rpx; padding: 20rpx; align-items: center; justify-content: space-between; gap: 18rpx; border: 2rpx solid #e1ddd8; border-radius: 18rpx; }
.room-quick-sheet__meter-copy { min-width: 0; flex: 1 1 auto; }
.room-quick-sheet__meter-title { display: block; color: #202020; font-size: 27rpx; font-weight: 700; }
.room-quick-sheet__meter-number { display: block; margin-top: 7rpx; color: #77716c; font-size: 22rpx; }
.room-quick-sheet__meter-action { flex: 0 0 auto; color: #b15d28; font-size: 23rpx; font-weight: 700; }
.room-quick-sheet__contract-modal { position: fixed; inset: 0; z-index: 1100; }
.room-quick-sheet__contract-backdrop { position: absolute; inset: 0; background: rgba(20, 33, 61, .4); }
.room-quick-sheet__contract-panel { position: absolute; right: 28rpx; bottom: 28rpx; left: 28rpx; padding: 28rpx; background: #fff; border-radius: 22rpx; }
.room-quick-sheet__contract-title { display: flex; align-items: center; justify-content: space-between; color: #202020; font-size: 30rpx; font-weight: 800; }
.room-quick-sheet__contract-empty { margin-top: 30rpx; padding: 44rpx 20rpx; color: #77716c; font-size: 24rpx; text-align: center; background: #faf9f7; border-radius: 16rpx; }
.room-quick-sheet__contract-note { display: block; margin-top: 16rpx; color: #9a928b; font-size: 21rpx; text-align: center; }
@media screen and (max-width: 360px) {
  .room-quick-sheet__row { align-items: flex-start; flex-direction: column; }
}
.room-quick-sheet__card {
  box-sizing: border-box;
  display: flex;
  width: calc(50% - 8rpx);
  min-height: 176rpx;
  padding: 20rpx;
  flex-direction: column;
  align-items: flex-start;
  gap: 8rpx;
  background: #fff8f3;
  border: 2rpx solid #f0ddd3;
  border-radius: 20rpx;
}
.room-quick-sheet__card-icon { height: 54rpx; color: #111; font-size: 36rpx; line-height: 54rpx; }
.room-quick-sheet__card-title { color: #8b6d64; font-size: 22rpx; font-weight: 700; line-height: 33rpx; }
.room-quick-sheet__card-value { max-width: 100%; overflow: hidden; color: #351b16; font-size: 24rpx; font-weight: 700; line-height: 32rpx; text-overflow: ellipsis; white-space: nowrap; }
.room-quick-sheet__card-add { color: #ea580c; font-size: 22rpx; font-weight: 700; line-height: 33rpx; }
.room-quick-sheet__card-hint { max-width: 100%; overflow: hidden; color: #8b6d64; font-size: 20rpx; line-height: 30rpx; text-overflow: ellipsis; white-space: nowrap; }
.room-quick-sheet__settings {
  display: flex;
  margin-top: 16rpx;
  padding: 22rpx 28rpx;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border: 2rpx solid #f0ddd3;
  border-radius: 20rpx;
}
.room-quick-sheet__settings-copy { display: flex; min-width: 0; flex-direction: column; gap: 4rpx; }
.room-quick-sheet__settings-title { color: #351b16; font-size: 26rpx; font-weight: 700; line-height: 39rpx; }
.room-quick-sheet__settings-sub { color: #8b6d64; font-size: 22rpx; line-height: 33rpx; }
.room-quick-sheet__settings-arrow { width: 28rpx; height: 28rpx; flex: 0 0 auto; }
.room-quick-sheet__delete {
  width: 100%;
  min-height: 44px;
  margin: 24rpx 0 8rpx;
  padding: 0;
  color: #dc2626;
  font-size: 28rpx;
  font-weight: 700;
  line-height: 44px;
  background: #fff;
  border: 2rpx solid #fecaca;
  border-radius: 999rpx;
}
.room-quick-sheet__delete::after { border: 0; }
</style>
