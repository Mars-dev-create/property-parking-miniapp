<script setup lang="ts">
import { onBackPress, onLoad, onShareAppMessage, onShow } from "@dcloudio/uni-app";
import { computed, nextTick, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppPage from "@/components/base/AppPage.vue";
import AppSelectField from "@/components/base/AppSelectField.vue";
import RoomBillingSection from "@/pages/building-extra/components/RoomBillingSection.vue";
import RoomSubjectsSection from "@/pages/building-extra/components/RoomSubjectsSection.vue";
import RoomFeaturesSection from "@/pages/building-extra/components/RoomFeaturesSection.vue";
import RoomUtilitiesSection from "@/components/utilities/RoomUtilitiesSection.vue";
import RoomVehiclesSection from "@/pages/building-extra/components/RoomVehiclesSection.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  CUSTOMER_NATURE_OPTIONS,
  CUSTOMER_TYPE_OPTIONS,
  createRoomDraft,
  livingStatusLabel,
  LIVING_STATUS_OPTIONS,
  USAGE_PURPOSE_OPTIONS,
  validateRoomDraft,
  type RoomDraft,
  type RoomDraftField,
} from "@/pages/building/model";
import { getRoom, updateRoom, type CustomerType, type RoomDetailData } from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

type PageStatus = "loading" | "ready" | "error" | "no-permission";

useProtectedPage();

const scopeStore = useScopeStore();

const status = ref<PageStatus>("loading");
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);

// 微信右上角转发：标题带户号，路径只带户号 ID，接收方走自己的登录与权限校验。
onShareAppMessage(() => ({
  title: room.value ? `${room.value.display_name} · 户号资料` : "物业管理助手 · 户号资料",
  path: roomId.value
    ? `/pages/building-extra/room/index?id=${roomId.value}`
    : "/pages/building/index",
}));
const draft = reactive<RoomDraft>({
  roomNo: "",
  displayName: "",
  areaSqm: "",
  livingStatus: "unknown",
  roomTags: "",
  usagePurpose: "unknown",
});
const errorMessage = ref("");
const submitError = ref("");
const invalidField = ref<RoomDraftField | null>(null);
const validationMessage = ref("");
const submitting = ref(false);
const editing = ref(false);
const picker = ref<"nature" | "type" | null>(null);
const classificationSaving = ref(false);
const roomFeaturesRef = ref<{ hasUnsavedChanges: boolean } | null>(null);
let allowBackNavigation = false;

const roomIsEditable = computed(
  () => room.value?.status === "active",
);
const canEditBuilding = computed(
  () => roomIsEditable.value && scopeStore.hasPermission("building.write"),
);
const canEditBilling = computed(
  () => roomIsEditable.value && scopeStore.hasPermission("property_fee.record"),
);
const canEditUtilities = computed(
  () => roomIsEditable.value && scopeStore.hasPermission("utility_fee.write"),
);
const canReadRoomFeatures = computed(
  () =>
    scopeStore.hasPermission("room_feature.read") ||
    scopeStore.hasPermission("room_feature.write"),
);
const canEditRoomFeatures = computed(
  () => roomIsEditable.value && scopeStore.hasPermission("room_feature.write"),
);
const fieldError = computed(() => (field: RoomDraftField) =>
  invalidField.value === field ? validationMessage.value : "",
);
const pageDescription = computed(() => "维护户号基础资料与使用情况。");
const heroMetaText = computed(() => {
  if (!room.value) return "";
  const parts = [
    room.value.building_name || "未设置楼栋",
    room.value.unit_name,
    `${room.value.floor_no}层`,
  ].filter(Boolean);
  if (room.value.area_sqm) parts.push(`${room.value.area_sqm} ㎡`);
  return parts.join(" · ");
});
const livingStatusDisplay = computed(() => {
  const value = room.value?.living_status;
  return value && value !== "unknown" ? livingStatusLabel(value) : "";
});
const roomAreaDisplay = computed(() => room.value?.area_sqm ?? "");

/**
 * 面积计费单价与每月应缴：默认单价取 2.50 元/㎡（与生成弹层预填值一致），
 * 用户可在生成弹层里改；这里只做首屏预览，帮助判断是否走面积计费。
 */
const AREA_DEFAULT_UNIT_PRICE = 2.5;
const areaUnitPrice = computed(() => AREA_DEFAULT_UNIT_PRICE.toFixed(2));
const areaMonthlyFee = computed(() => {
  const area = Number(room.value?.area_sqm ?? 0);
  if (!Number.isFinite(area) || area <= 0) return "0.00";
  return (area * AREA_DEFAULT_UNIT_PRICE).toFixed(2);
});

/** 跳到物业费页并预选「按建筑面积」计费方式。 */
function openAreaBilling() {
  if (!room.value) return;
  uni.navigateTo({
    url: `/pages/building-extra/room-fee/index?room_id=${room.value.room_id}&pricing=area`,
  });
}
const customerNatureDisplay = computed(() =>
  room.value?.customer_nature_score == null
    ? ""
    : (CUSTOMER_NATURE_OPTIONS.find(
        (option) => option.value === room.value?.customer_nature_score,
      )?.label ?? ""),
);
const customerTypeDisplay = computed(() =>
  room.value?.customer_type
    ? (CUSTOMER_TYPE_OPTIONS.find(
        (option) => option.value === room.value?.customer_type,
      )?.label ?? "")
    : "",
);
const roomTagsDisplay = computed(() =>
  room.value?.room_tags.length ? room.value.room_tags.join("、") : "",
);

function statusChipStyle(option: { value: string; color: string }, selected: boolean) {
  if (selected) return { color: "#ffffff", background: option.color, borderColor: option.color };
  return { color: "#351b16", background: "#ffffff", borderColor: option.color };
}

function applyRoom(nextRoom: RoomDetailData) {
  room.value = nextRoom;
  Object.assign(draft, createRoomDraft(nextRoom));
}

async function loadRoom() {
  if (!roomId.value) {
    status.value = "error";
    errorMessage.value = "缺少户号编号，无法加载详情";
    return;
  }
  status.value = "loading";
  errorMessage.value = "";
  try {
    applyRoom(await getRoom(roomId.value));
    status.value = "ready";
    // 从住户登记页保存回来时，等 DOM 渲染完再滚到住户分区，让用户看到刚存的数据落在哪。
    if (pendingAnchor.value) {
      const anchor = pendingAnchor.value;
      pendingAnchor.value = "";
      await nextTick();
      setTimeout(() => scrollToAnchor(anchor), 300);
    }
  } catch (error) {
    room.value = null;
    const permissionDenied = error instanceof ApiClientError && error.statusCode === 403;
    status.value = permissionDenied ? "no-permission" : "error";
    errorMessage.value =
      error instanceof ApiClientError ? error.message : "户号详情加载失败，请稍后重试";
  }
}

/** 把页面滚动到指定分区。H5 用 DOM scrollIntoView，小程序用 uni.pageScrollTo。 */
function scrollToAnchor(anchor: string) {
  const selector = `#room-anchor-${anchor}`;
  // #ifdef H5
  const el = document.querySelector(selector);
  if (el) {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  // #endif
  // #ifndef H5
  uni.pageScrollTo({ selector, duration: 300, fail: () => {} });
  // #endif
}

async function submit() {
  if (!room.value || !canEditBuilding.value || submitting.value) return;
  submitError.value = "";
  invalidField.value = null;
  validationMessage.value = "";
  const result = validateRoomDraft(draft, room.value.version);
  if (!result.ok) {
    invalidField.value = result.field;
    validationMessage.value = result.message;
    uni.showToast({ title: result.message, icon: "none" });
    return;
  }

  submitting.value = true;
  try {
    applyRoom(await updateRoom(room.value.room_id, result.value));
    editing.value = false;
    uni.showToast({ title: "户号资料已保存", icon: "success" });
  } catch (error) {
    submitError.value =
      error instanceof ApiClientError ? error.message : "户号资料保存失败，请稍后重试";
  } finally {
    submitting.value = false;
  }
}

async function saveClassification(
  field: "customer_nature_score" | "customer_type",
  value: number | CustomerType,
) {
  if (!room.value || !canEditBuilding.value || classificationSaving.value) return;
  classificationSaving.value = true;
  submitError.value = "";
  try {
    applyRoom(
      await updateRoom(room.value.room_id, {
        version: room.value.version,
        [field]: value,
      }),
    );
    picker.value = null;
    uni.showToast({ title: "分类已保存", icon: "success" });
  } catch (error) {
    submitError.value = error instanceof ApiClientError ? error.message : "分类保存失败，请稍后重试";
  } finally {
    classificationSaving.value = false;
  }
}

const pendingAnchor = ref<string>("");

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  // 从住户登记页保存后回来时带 anchor=resident，加载完要滚到住户分区。
  pendingAnchor.value = typeof options?.anchor === "string" ? options.anchor : "";
  void loadRoom();
});

const sectionRefreshKey = ref(0);
let skipFirstShow = true;
onShow(() => {
  if (skipFirstShow) {
    skipFirstShow = false;
    return;
  }
  // 从业主/租户/车辆等子页返回时，父页不会重新创建；主动刷新户号与各分区。
  sectionRefreshKey.value += 1;
  void loadRoom();
});

onBackPress(() => {
  if (allowBackNavigation || !roomFeaturesRef.value?.hasUnsavedChanges) return false;
  void uni
    .showModal({
      title: "居住特征尚未保存",
      content: "离开后本次修改会丢失，确认继续返回吗？",
      confirmText: "放弃修改",
      confirmColor: "#c9363d",
    })
    .then((result) => {
      if (!result.confirm) return;
      allowBackNavigation = true;
      uni.navigateBack();
    });
  return true;
});
</script>

<template>
  <AppPage
    :title="room?.display_name || '户号详情'"
    :description="pageDescription"
    :show-scope-context="false"
    :state="status === 'ready' ? null : status"
    :state-title="
      status === 'loading'
        ? '正在加载户号详情'
        : status === 'no-permission'
          ? '无权查看户号详情'
          : '户号详情加载失败'
    "
    :state-description="errorMessage"
    :state-action-label="status === 'error' && roomId ? '重新加载' : ''"
    @state-action="loadRoom"
  >
    <template v-if="room">
      <view class="room-hero">
        <text v-if="livingStatusDisplay" class="room-hero__status-tag">{{ livingStatusDisplay }}</text>
        <text class="room-hero__meta">{{ heroMetaText }}</text>
      </view>

      <!-- 面积计费卡片：把「按建筑面积计费」从生成弹层里提到首屏，直接算出每月应缴 -->
      <view class="area-fee-card" data-testid="room-area-fee-card">
        <view class="area-fee-card__head">
          <text class="area-fee-card__title">按面积计费</text>
          <text class="area-fee-card__unit">元/㎡ · 月</text>
        </view>
        <template v-if="roomAreaDisplay">
          <view class="area-fee-card__row">
            <text class="area-fee-card__label">建筑面积</text>
            <text class="area-fee-card__value">{{ roomAreaDisplay }} ㎡</text>
          </view>
          <view class="area-fee-card__row">
            <text class="area-fee-card__label">单价</text>
            <text class="area-fee-card__value">¥{{ areaUnitPrice }}</text>
          </view>
          <view class="area-fee-card__row area-fee-card__row--total">
            <text class="area-fee-card__label">每月应缴</text>
            <text class="area-fee-card__total">¥{{ areaMonthlyFee }}</text>
          </view>
          <AppButton
            variant="primary"
            :block="true"
            :disabled="!canEditBuilding"
            data-testid="room-area-fee-generate"
            @click="openAreaBilling"
          >按面积生成账单</AppButton>
        </template>
        <template v-else>
          <text class="area-fee-card__empty">该户号尚未登记建筑面积，无法按面积计费。</text>
          <AppButton
            variant="secondary"
            :block="true"
            :disabled="!canEditBuilding"
            data-testid="room-area-fee-register"
            @click="editing = true"
          >去登记面积</AppButton>
        </template>
      </view>

      <view class="attr-card">
        <view
          class="attr-row"
          :class="{ 'attr-row--disabled': !canEditBuilding }"
          :role="canEditBuilding ? 'button' : ''"
          aria-label="编辑建筑面积"
          @click="canEditBuilding && (editing = true)"
        >
          <text class="attr-row__label">建筑面积</text>
          <text class="attr-row__value" :class="{ 'attr-row__value--muted': !roomAreaDisplay }">
            {{ roomAreaDisplay ? `${roomAreaDisplay} ㎡` : "未设置" }}
          </text>
          <text class="attr-row__arrow" aria-hidden="true">›</text>
        </view>
        <view
          class="attr-row"
          :class="{ 'attr-row--disabled': !canEditBuilding }"
          :role="canEditBuilding ? 'button' : ''"
          data-testid="room-sheet-nature"
          :aria-label="`客户性质${customerNatureDisplay}`"
          @click="canEditBuilding && (picker = 'nature')"
        >
          <text class="attr-row__label">客户性质</text>
          <text class="attr-row__value" :class="{ 'attr-row__value--muted': !customerNatureDisplay }">
            {{ customerNatureDisplay || "未设置" }}
          </text>
          <text class="attr-row__arrow" aria-hidden="true">›</text>
        </view>
        <view
          class="attr-row"
          :class="{ 'attr-row--disabled': !canEditBuilding }"
          :role="canEditBuilding ? 'button' : ''"
          data-testid="room-sheet-type"
          :aria-label="`客户类型${customerTypeDisplay}`"
          @click="canEditBuilding && (picker = 'type')"
        >
          <text class="attr-row__label">客户类型</text>
          <text class="attr-row__value" :class="{ 'attr-row__value--muted': !customerTypeDisplay }">
            {{ customerTypeDisplay || "未设置" }}
          </text>
          <text class="attr-row__arrow" aria-hidden="true">›</text>
        </view>
        <view
          class="attr-row"
          :class="{ 'attr-row--disabled': !canEditBuilding }"
          :role="canEditBuilding ? 'button' : ''"
          aria-label="编辑居住状态"
          @click="canEditBuilding && (editing = true)"
        >
          <text class="attr-row__label">居住状态</text>
          <text class="attr-row__value" :class="{ 'attr-row__value--muted': !livingStatusDisplay }">
            {{ livingStatusDisplay || "未设置" }}
          </text>
          <text class="attr-row__arrow" aria-hidden="true">›</text>
        </view>
        <view
          class="attr-row"
          :class="{ 'attr-row--disabled': !canEditBuilding }"
          :role="canEditBuilding ? 'button' : ''"
          aria-label="编辑备注标签"
          @click="canEditBuilding && (editing = true)"
        >
          <text class="attr-row__label">备注标签</text>
          <text class="attr-row__value" :class="{ 'attr-row__value--muted': !roomTagsDisplay }">
            {{ roomTagsDisplay || "暂无" }}
          </text>
          <text class="attr-row__arrow" aria-hidden="true">›</text>
        </view>
      </view>

      <view id="room-anchor-resident" class="room-anchor">
        <RoomSubjectsSection :key="`subjects-${sectionRefreshKey}`" :room-id="room.room_id" :editable="canEditBuilding" />
      </view>
      <view v-if="editing" class="room-editor-sheet">
        <view class="room-editor-sheet__backdrop" @click="editing = false" />
        <view class="room-editor-sheet__panel">
          <view class="room-editor-sheet__header">
            <text class="room-editor-sheet__title">编辑 {{ room.display_name }}</text>
            <text class="room-editor-sheet__close" @click="editing = false">×</text>
          </view>
          <view class="room-form">
        <view class="room-form__section">
          <text class="room-form__title">基础资料</text>
          <view class="room-form__grid room-form__grid--two">
            <AppFormField
              v-model="draft.roomNo"
              label="房号"
              placeholder="如 01A"
              :maxlength="16"
              :disabled="!canEditBuilding || submitting"
              :error="fieldError('roomNo')"
            />
            <AppFormField
              v-model="draft.displayName"
              label="显示名"
              placeholder="如 3A01（留空自动按楼层-房号生成）"
              :maxlength="50"
              :disabled="!canEditBuilding || submitting"
              :error="fieldError('displayName')"
            />
            <AppFormField
              v-model="draft.areaSqm"
              label="建筑面积（㎡）"
              placeholder="如 98.50"
              input-type="digit"
              :disabled="!canEditBuilding || submitting"
              :error="fieldError('areaSqm')"
            />
          </view>
          <view class="room-form__field">
            <text class="room-form__label">居住状态</text>
            <view class="room-form__status-options">
              <button
                v-for="option in LIVING_STATUS_OPTIONS"
                :key="option.value"
                class="room-form__status-chip"
                :class="{ 'room-form__status-chip--selected': draft.livingStatus === option.value }"
                :disabled="!canEditBuilding || submitting"
                :style="statusChipStyle(option, draft.livingStatus === option.value)"
                @click="draft.livingStatus = option.value"
              >{{ option.label }}</button>
            </view>
          </view>
        </view>

        <view class="room-form__section">
          <text class="room-form__title">户号使用情况</text>
          <AppNotice
            tone="info"
            title="业主和租户以主体关系为准"
            description="这里仅记录房屋使用事实；正式业主、家庭成员和租户请在上方“户号主体”中登记。"
          />
          <AppSelectField
            v-model="draft.usagePurpose"
            label="使用用途"
            :options="USAGE_PURPOSE_OPTIONS"
            :disabled="!canEditBuilding || submitting"
          />
          <AppFormField
            v-model="draft.roomTags"
            label="户号标签"
            placeholder="如 老人、重点关注"
            :maxlength="320"
            :disabled="!canEditBuilding || submitting"
            :error="fieldError('roomTags')"
          />
        </view>

        <AppNotice
          v-if="submitError"
          tone="error"
          title="保存失败"
          :description="submitError"
        />

        <AppButton
          v-if="canEditBuilding"
          :loading="submitting"
          :disabled="submitting"
          @click="submit"
        >
          {{ submitting ? "正在保存…" : "保存户号资料" }}
        </AppButton>
          </view>
        </view>
      </view>

      <RoomFeaturesSection
        ref="roomFeaturesRef"
        :room-id="room.room_id"
        :living-status="room.living_status"
        :readable="canReadRoomFeatures"
        :editable="canEditRoomFeatures"
      />

      <RoomVehiclesSection :key="`vehicles-${sectionRefreshKey}`" :room-id="room.room_id" :editable="canEditBuilding" />
      <RoomBillingSection
        :key="`billing-${sectionRefreshKey}`"
        :room-id="room.room_id"
        :area-sqm="room.area_sqm"
        :editable="canEditBilling"
      />
      <RoomUtilitiesSection :key="`utilities-${sectionRefreshKey}`" :room-id="room.room_id" :editable="canEditUtilities" />

      <text v-if="!canEditBuilding" class="room-footnote">
        当前角色没有户号资料编辑权限，仍可按授权查看与处理费用。
      </text>

      <view v-if="canEditBuilding" class="room-page__spacer" aria-hidden="true" />

      <view v-if="canEditBuilding" class="room-page__footer">
        <AppButton
          variant="primary"
          block
          data-testid="edit-room-profile"
          @click="editing = true"
        >
          编辑户号资料
        </AppButton>
      </view>

      <view v-if="picker" class="picker-sheet">
        <view class="picker-sheet__backdrop" @click="picker = null" />
        <view class="picker-sheet__panel">
          <view class="picker-sheet__header">
            <text>{{ picker === "nature" ? "选择客户性质" : "选择客户类型" }}</text>
            <text @click="picker = null">×</text>
          </view>
          <view
            v-for="option in picker === 'nature' ? CUSTOMER_NATURE_OPTIONS : CUSTOMER_TYPE_OPTIONS"
            :key="String(option.value)"
            class="picker-option"
            data-testid="room-sheet-class-option"
            :class="{
              'picker-option--selected':
                (picker === 'nature' && room.customer_nature_score === option.value) ||
                (picker === 'type' && room.customer_type === option.value),
            }"
            @click="saveClassification(picker === 'nature' ? 'customer_nature_score' : 'customer_type', option.value)"
          >
            <view
              class="picker-option__mark"
              :class="picker === 'type' ? 'picker-option__mark--badge' : 'picker-option__mark--dot'"
              :style="{ background: option.color }"
            >{{ picker === "type" ? option.value : "" }}</view>
            <view class="picker-option__copy">
              <text class="picker-option__title">{{ option.label }}</text>
              <text class="picker-option__desc">{{ option.description }}</text>
            </view>
            <text
              v-if="(picker === 'nature' && room.customer_nature_score === option.value) || (picker === 'type' && room.customer_type === option.value)"
              class="picker-option__check"
            >✓</text>
          </view>
        </view>
      </view>
    </template>
  </AppPage>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

/* 分区锚点：滚动定位到住户分区时，给顶部留出呼吸间距，避免贴边 */
.room-anchor {
  scroll-margin-top: 24rpx;
}

.room-form {
  display: flex;
  padding-top: $spacing-2;
  flex-direction: column;
  gap: $spacing-3;
}

/* 面积计费卡片：首屏可见，不用进生成弹层才知道每月该收多少 */
.area-fee-card {
  display: flex;
  margin-bottom: $spacing-2;
  padding: $spacing-2;
  flex-direction: column;
  gap: $spacing-1;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card-soft;
}

.area-fee-card__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: $spacing-1;
}

.area-fee-card__title {
  color: $color-text-primary;
  font-size: $font-body;
  font-weight: 800;
}

.area-fee-card__unit {
  color: $color-text-muted;
  font-size: $font-micro;
}

.area-fee-card__row {
  display: flex;
  min-height: 48rpx;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
}

.area-fee-card__label {
  color: $color-text-secondary;
  font-size: $font-small;
}

.area-fee-card__value {
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 600;
}

.area-fee-card__row--total {
  padding-top: $spacing-1;
  border-top: 2rpx dashed $color-border-subtle;
}

.area-fee-card__total {
  color: $color-primary-text;
  font-size: $font-title;
  font-weight: 800;
}

.area-fee-card__empty {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 40rpx;
}

.room-hero {
  display: flex;
  padding: 22rpx 24rpx 26rpx;
  margin-bottom: 20rpx;
  flex-direction: column;
  gap: 10rpx;
}

.room-hero__status-tag {
  display: inline-flex;
  align-self: flex-start;
  height: 44rpx;
  padding: 0 18rpx;
  align-items: center;
  color: #57352d;
  font-size: 21rpx;
  font-weight: 800;
  background: #fff1ec;
  border: 1rpx solid #f3d8cf;
  border-radius: $radius-pill;
}

.room-hero__meta {
  display: block;
  color: #8b6d64;
  font-size: 25rpx;
  line-height: 38rpx;
}

.attr-card {
  display: flex;
  margin-bottom: 20rpx;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border: 1rpx solid #f0ddd3;
  border-radius: 24rpx;
}

.attr-row {
  display: flex;
  min-height: 96rpx;
  padding: 0 28rpx;
  align-items: center;
  gap: 16rpx;
}

.attr-row + .attr-row {
  border-top: 1rpx solid #f5e7de;
}

.attr-row--disabled {
  opacity: 0.65;
}

.attr-row:active {
  background: #fffaf7;
}

.attr-row__label {
  flex: 0 0 auto;
  color: #351b16;
  font-size: 26rpx;
  font-weight: 700;
}

.attr-row__value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: #6e625d;
  font-size: 25rpx;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.attr-row__value--muted {
  color: #a8938a;
}

.attr-row__arrow {
  flex: 0 0 auto;
  color: #c8b3a8;
  font-size: 24rpx;
  line-height: 1;
}

.room-footnote {
  display: block;
  padding: 10rpx 4rpx 0;
  color: #a8938a;
  font-size: 22rpx;
  line-height: 34rpx;
}

.room-page__spacer {
  height: 180rpx;
}

.room-page__footer {
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 10;
  padding: 12rpx 28rpx calc(20rpx + env(safe-area-inset-bottom));
  background: #fff;
  border-top: 1rpx solid #f0ddd3;
}

.room-editor-sheet, .picker-sheet { position: fixed; z-index: 20; inset: 0; }
.room-editor-sheet__backdrop, .picker-sheet__backdrop { position: absolute; inset: 0; background: rgba(45, 24, 18, .42); }
.room-editor-sheet__panel, .picker-sheet__panel { position: absolute; right: 0; bottom: 0; left: 0; max-height: 70vh; padding: 24rpx 24rpx 34rpx; overflow-y: auto; background: #fffaf7; border-radius: 24rpx 24rpx 0 0; box-shadow: 0 -8rpx 30rpx rgba(75, 39, 28, .18); }
.room-editor-sheet__header, .picker-sheet__header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 18rpx; }
.room-editor-sheet__title, .picker-sheet__header text:first-child { color: #351b16; font-size: 30rpx; font-weight: 800; }
/* 关闭按钮命中区 88rpx（约 48.6px @414 视口），字号保持 40rpx 视觉不变 */
.room-editor-sheet__close, .picker-sheet__header text:last-child { display: flex; min-width: 88rpx; min-height: 88rpx; padding: 4rpx 12rpx; align-items: center; justify-content: center; color: #9c7d73; font-size: 40rpx; line-height: 1; }
.picker-option { display: flex; align-items: flex-start; gap: 16rpx; padding: 20rpx 16rpx; margin-bottom: 12rpx; background: #fff; border: 1rpx solid #f2e3de; border-radius: 18rpx; color: #57352d; font-size: 27rpx; }
.picker-option--selected { background: #eef6fb; border-color: #8ebfd6; }
.picker-option__mark { flex: 0 0 auto; }
.picker-option__mark--dot { width: 16rpx; height: 16rpx; margin-top: 12rpx; border-radius: 50%; }
.picker-option__mark--badge { width: 40rpx; height: 40rpx; margin-top: 4rpx; display: flex; align-items: center; justify-content: center; border-radius: 10rpx; color: #fff; font-size: 22rpx; font-weight: 800; }
.picker-option__copy { min-width: 0; display: flex; flex: 1 1 auto; flex-direction: column; gap: 6rpx; }
.picker-option__title { color: #111827; font-size: 28rpx; font-weight: 750; line-height: 1.3; }
.picker-option__desc { color: #6b7280; font-size: 22rpx; line-height: 1.45; }
.picker-option__value { display: inline-flex; width: 54rpx; height: 54rpx; align-items: center; justify-content: center; background: #fff0ea; border-radius: 50%; color: #b94834; font-weight: 800; }
.picker-option__check { margin-left: auto; margin-top: 6rpx; width: 36rpx; height: 36rpx; display: flex; align-items: center; justify-content: center; border-radius: 50%; color: #fff; font-size: 22rpx; font-weight: 800; background: #3b82f6; }

.room-form__field {
  display: flex;
  flex-direction: column;
  gap: 10rpx;
}

.room-form__label {
  color: $color-text-secondary;
  font-size: $font-small;
  font-weight: 650;
}

.room-form__status-options {
  display: flex;
  flex-wrap: wrap;
  gap: 12rpx;
}

.room-form__status-chip {
  display: inline-flex;
  min-height: 72rpx;
  margin: 0;
  padding: 0 24rpx;
  align-items: center;
  justify-content: center;
  color: $color-text-primary;
  font-size: $font-small;
  font-weight: 650;
  background: $color-surface;
  border: 3rpx solid $color-border;
  border-radius: 16rpx;
}

.room-form__status-chip::after {
  border: 0;
}

.room-form__status-chip[disabled] {
  opacity: 0.55;
}

.room-form__section {
  display: flex;
  padding-bottom: $spacing-3;
  flex-direction: column;
  gap: $spacing-2;
  border-bottom: 2rpx solid $color-border;
}

.room-form__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 700;
}

.room-form__grid { display: grid; gap: $spacing-2; }
.room-form__grid--two { grid-template-columns: repeat(2, minmax(0, 1fr)); }

@media (max-width: 360px) {
  .room-form__grid--two { grid-template-columns: 1fr; }
}
</style>
