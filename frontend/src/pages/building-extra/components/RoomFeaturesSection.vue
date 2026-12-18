<script setup lang="ts">
import { computed, onMounted, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppButton from "@/components/base/AppButton.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import {
  listRoomFeatures,
  updateRoomFeatures,
  type LivingStatus,
  type RoomFeatureGroup,
  type RoomFeatureItemData,
  type RoomFeaturePresence,
  type UpdatedRoomFeatureItemData,
  type UpdateRoomFeatureItemInput,
} from "@/services/buildings";

type SectionStatus = "loading" | "ready" | "error" | "no-permission";

type FeatureDraft = Omit<RoomFeatureItemData, "quantity" | "note"> & {
  quantityText: string;
  noteText: string;
  baseline: string;
  fieldError: string;
};

const props = defineProps<{
  roomId: string;
  readable: boolean;
  editable: boolean;
  livingStatus: LivingStatus;
}>();

const status = ref<SectionStatus>(props.readable ? "loading" : "no-permission");
const errorMessage = ref("");
const drafts = ref<FeatureDraft[]>([]);
const activeDraft = ref<FeatureDraft | null>(null);
const savingItem = ref(false);
const submitError = ref("");
const successMessage = ref("");
const panelError = ref("");

const presenceOptions: { value: RoomFeaturePresence; label: string }[] = [
  { value: "unregistered", label: "未登记" },
  { value: "none", label: "无" },
  { value: "present", label: "有" },
];

const groupOrder: Record<RoomFeatureGroup, number> = {
  people: 0,
  pets: 1,
  household: 2,
};

const orderedDrafts = computed(() =>
  [...drafts.value].sort(
    (a, b) => groupOrder[a.group] - groupOrder[b.group] || a.display_order - b.display_order,
  ),
);
const completedCount = computed(
  () => drafts.value.filter((item) => item.presence !== "unregistered").length,
);
const hasUnsavedChanges = computed(
  () =>
    activeDraft.value !== null &&
    draftSignature(activeDraft.value) !== activeDraft.value.baseline,
);
const vacantConflict = computed(
  () =>
    props.livingStatus === "vacant" &&
    drafts.value.some(
      (item) =>
        item.group === "people" &&
        item.presence === "present" &&
        Number(item.quantityText) > 0,
    ),
);

function normalizedNote(value: string): string {
  return value.trim().replace(/\s+/g, " ");
}

function normalizedQuantity(item: FeatureDraft): number | null {
  if (item.value_kind !== "quantity" || item.presence === "unregistered") return null;
  if (item.presence === "none") return 0;
  const value = Number(item.quantityText);
  return Number.isInteger(value) ? value : null;
}

function draftSignature(item: FeatureDraft): string {
  return JSON.stringify({
    presence: item.presence,
    quantity: normalizedQuantity(item),
    flagValue:
      item.value_kind === "flag" && item.presence !== "unregistered"
        ? item.presence === "present"
        : null,
    note: item.presence === "unregistered" ? "" : normalizedNote(item.noteText),
  });
}

function createDraft(item: RoomFeatureItemData): FeatureDraft {
  const draft: FeatureDraft = {
    ...item,
    quantityText: item.quantity === null ? "" : String(item.quantity),
    noteText: item.note ?? "",
    baseline: "",
    fieldError: "",
  };
  draft.baseline = draftSignature(draft);
  return draft;
}

function statusLabel(item: FeatureDraft): string {
  if (item.presence === "unregistered") return "未登记";
  if (item.presence === "none") return "无";
  if (item.value_kind === "flag") return "有";
  const value = Number(item.quantityText);
  return `${Number.isInteger(value) && value > 0 ? value : "有"}${item.unit ?? ""}`;
}

function hasVisibleNote(item: FeatureDraft): boolean {
  return item.has_note || normalizedNote(item.noteText).length > 0;
}

function setPresence(item: FeatureDraft, presence: RoomFeaturePresence) {
  if (!props.editable || savingItem.value) return;
  item.fieldError = "";
  panelError.value = "";
  item.presence = presence;
  if (presence === "unregistered") {
    item.quantityText = "";
    item.flag_value = null;
    item.noteText = "";
  } else if (item.value_kind === "quantity") {
    item.quantityText = presence === "none" ? "0" : String(Math.max(1, Number(item.quantityText) || 1));
    item.flag_value = null;
  } else {
    item.quantityText = "";
    item.flag_value = presence === "present";
  }
  successMessage.value = "";
}

function changeQuantity(item: FeatureDraft, delta: number) {
  if (!props.editable || item.presence !== "present" || savingItem.value) return;
  const current = Number(item.quantityText) || 1;
  item.quantityText = String(Math.min(99, Math.max(1, current + delta)));
  item.fieldError = "";
  panelError.value = "";
  successMessage.value = "";
}

function handleQuantityInput(item: FeatureDraft, event: unknown) {
  const value = (event as { detail?: { value?: string } }).detail?.value ?? "";
  item.quantityText = value.replace(/\D/g, "").slice(0, 2);
  item.fieldError = "";
  panelError.value = "";
  successMessage.value = "";
}

function handleNoteInput(item: FeatureDraft, event: unknown) {
  item.noteText = (event as { detail?: { value?: string } }).detail?.value ?? "";
  item.fieldError = "";
  panelError.value = "";
  successMessage.value = "";
}

function formatVerifiedAt(value: string | null): string {
  if (!value) return "尚未核实";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "核实时间未知";
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function validateDraft(item: FeatureDraft): UpdateRoomFeatureItemInput | null {
  item.fieldError = "";
  const note = normalizedNote(item.noteText);
  if (note.length > 300) {
    item.fieldError = "备注最多 300 字";
    return null;
  }
  if (item.presence === "unregistered") {
    return {
      code: item.code,
      version: item.version,
      presence: item.presence,
      quantity: null,
      flag_value: null,
      note: null,
    };
  }
  if (item.value_kind === "quantity") {
    const quantity = normalizedQuantity(item);
    if (quantity === null || quantity < 0 || quantity > 99) {
      item.fieldError = item.presence === "present" ? "数量必须为 1–99" : "数量无效";
      return null;
    }
    if (item.presence === "present" && quantity === 0) {
      item.fieldError = "选择“有”时数量必须大于 0";
      return null;
    }
    return {
      code: item.code,
      version: item.version,
      presence: item.presence,
      quantity,
      flag_value: null,
      note: note || null,
    };
  }
  return {
    code: item.code,
    version: item.version,
    presence: item.presence,
    quantity: null,
    flag_value: item.presence === "present",
    note: note || null,
  };
}

async function loadFeatures() {
  if (!props.readable) {
    status.value = "no-permission";
    return;
  }
  status.value = "loading";
  errorMessage.value = "";
  submitError.value = "";
  try {
    const data = await listRoomFeatures(props.roomId, props.editable);
    drafts.value = data.items
      .filter((item) => item.grid_visible !== false)
      .map(createDraft);
    status.value = "ready";
  } catch (error) {
    const denied = error instanceof ApiClientError && error.statusCode === 403;
    status.value = denied ? "no-permission" : "error";
    errorMessage.value = error instanceof ApiClientError ? error.message : "户号特征加载失败，请稍后重试";
  }
}

function openItem(item: FeatureDraft) {
  if (!props.editable || savingItem.value) return;
  panelError.value = "";
  const copy: FeatureDraft = {
    ...item,
    quantityText: String(item.quantityText),
    noteText: String(item.noteText),
    baseline: "",
    fieldError: "",
  };
  copy.baseline = draftSignature(copy);
  activeDraft.value = copy;
}

function closePanel() {
  if (savingItem.value) return;
  activeDraft.value = null;
  panelError.value = "";
}

function applyUpdatedItem(draft: FeatureDraft, next: UpdatedRoomFeatureItemData) {
  draft.presence = next.presence;
  draft.quantityText = next.quantity === null ? "" : String(next.quantity);
  draft.flag_value = next.flag_value;
  draft.has_note = next.has_note;
  draft.verified_at = next.verified_at;
  draft.verified_by_member_id = next.verified_by_member_id;
  draft.verified_by_name = next.verified_by_member_id ? "当前操作人" : null;
  draft.version = next.version;
  draft.baseline = draftSignature(draft);
  draft.fieldError = "";
}

async function saveActiveItem() {
  const item = activeDraft.value;
  if (!props.editable || !item || savingItem.value) return;
  submitError.value = "";
  successMessage.value = "";
  panelError.value = "";
  const normalized = validateDraft(item);
  if (!normalized) {
    uni.showToast({ title: item.fieldError || "请检查特征数据", icon: "none" });
    return;
  }

  savingItem.value = true;
  try {
    const data = await updateRoomFeatures(props.roomId, { items: [normalized] });
    const next = data.items.find((updated) => updated.code === item.code);
    if (next) {
      const draft = drafts.value.find((candidate) => candidate.code === item.code);
      if (draft) applyUpdatedItem(draft, next);
    }
    successMessage.value = data.idempotency_replayed ? "已确认此前保存结果" : "户号特征已保存";
    uni.showToast({ title: successMessage.value, icon: "success" });
    activeDraft.value = null;
  } catch (error) {
    panelError.value = error instanceof ApiClientError ? error.message : "户号特征保存失败，请稍后重试";
  } finally {
    savingItem.value = false;
  }
}

defineExpose({ hasUnsavedChanges });
onMounted(() => void loadFeatures());
</script>

<template>
  <view class="room-features" data-testid="room-features-section">
    <view class="room-features__heading">
      <view>
        <text class="room-features__eyebrow">结构化档案</text>
        <text class="room-features__title">居住特征</text>
      </view>
      <text v-if="status === 'ready'" class="room-features__progress">
        已完成 {{ completedCount }} / {{ drafts.length }} 项
      </text>
    </view>

    <AppStatePanel
      v-if="status !== 'ready'"
      :kind="status === 'loading' ? 'loading' : status"
      :title="status === 'no-permission' ? '无权查看居住特征' : status === 'error' ? '居住特征加载失败' : '正在读取居住特征'"
      :description="errorMessage"
      :action-label="status === 'error' ? '重新加载' : ''"
      @action="loadFeatures"
    />

    <template v-else>
      <AppNotice
        v-if="vacantConflict"
        tone="warning"
        title="居住状态与人数可能不一致"
        description="户号当前标记为空置，但仍登记了实际居住人员。请核对后再保存。"
      />
      <AppNotice v-if="submitError" tone="error" title="保存失败" :description="submitError" />
      <AppNotice v-if="successMessage" tone="success" title="保存完成" :description="successMessage" />

      <view class="feature-grid">
        <view
          v-for="item in orderedDrafts"
          :key="item.code"
          class="feature-cell"
          :class="{ 'feature-cell--clickable': editable }"
          :role="editable ? 'button' : ''"
          :aria-label="editable ? `编辑${item.label}状态` : ''"
          :data-testid="`room-feature-row-${item.code}`"
          @click="openItem(item)"
        >
          <text class="feature-cell__label">{{ item.label }}</text>
          <view class="feature-cell__tag" :class="`feature-cell__tag--${item.presence}`">
            <text v-if="hasVisibleNote(item)" class="feature-cell__note-dot" aria-hidden="true" />
            <text>{{ statusLabel(item) }}</text>
            <text v-if="editable" class="feature-cell__arrow" aria-hidden="true">›</text>
          </view>
        </view>
      </view>
      <text v-if="editable" class="feature-grid__hint">
        点任意一项的状态标签即可登记；带橙点的表示这一项有备注。
      </text>
    </template>

    <view v-if="editable && activeDraft" class="feature-edit-sheet" data-testid="room-feature-edit-sheet">
      <view class="feature-edit-sheet__backdrop" @click="closePanel" />
      <view class="feature-edit-sheet__panel" catchtouchmove>
        <view class="feature-edit-sheet__bar" aria-hidden="true" />
        <view class="feature-edit-sheet__head">
          <text class="feature-edit-sheet__title">{{ activeDraft.label }}</text>
          <text class="feature-edit-sheet__cancel" role="button" aria-label="取消" @click="closePanel">取消</text>
        </view>
        <text class="feature-edit-sheet__desc">{{ activeDraft.definition }}</text>

        <view class="feature-edit-sheet__picks" role="group" :aria-label="`${activeDraft.label}登记状态`">
          <view
            v-for="option in presenceOptions"
            :key="option.value"
            class="feature-edit-sheet__pick"
            :class="{ 'feature-edit-sheet__pick--on': activeDraft.presence === option.value }"
            :aria-pressed="activeDraft.presence === option.value"
            @click="setPresence(activeDraft, option.value)"
          >
            {{ option.label }}
          </view>
        </view>

        <view
          v-if="activeDraft.value_kind === 'quantity' && activeDraft.presence === 'present'"
          class="feature-edit-sheet__quantity"
        >
          <text class="feature-edit-sheet__quantity-label">数量（{{ activeDraft.unit }}）</text>
          <view class="feature-edit-sheet__stepper">
            <view
              class="feature-edit-sheet__stepper-button"
              :class="{ 'feature-edit-sheet__stepper-button--disabled': Number(activeDraft.quantityText) <= 1 }"
              role="button"
              aria-label="减少数量"
              @click="changeQuantity(activeDraft, -1)"
            >−</view>
            <input
              class="feature-edit-sheet__stepper-value"
              type="number"
              inputmode="numeric"
              maxlength="2"
              :value="activeDraft.quantityText"
              :aria-label="`${activeDraft.label}数量`"
              @input="handleQuantityInput(activeDraft, $event)"
            />
            <view
              class="feature-edit-sheet__stepper-button"
              :class="{ 'feature-edit-sheet__stepper-button--disabled': Number(activeDraft.quantityText) >= 99 }"
              role="button"
              aria-label="增加数量"
              @click="changeQuantity(activeDraft, 1)"
            >＋</view>
          </view>
        </view>

        <view v-if="activeDraft.presence !== 'unregistered'" class="feature-edit-sheet__note">
          <text class="feature-edit-sheet__note-label">备注（选填）</text>
          <textarea
            class="feature-edit-sheet__note-control"
            :value="activeDraft.noteText"
            :maxlength="300"
            :disabled="savingItem"
            placeholder="只记录必要信息，不要填写身份证、疾病诊断等敏感内容"
            @input="handleNoteInput(activeDraft, $event)"
          />
          <text class="feature-edit-sheet__note-help">
            {{ activeDraft.noteText.length }} / 300 · 备注不会出现在网格与统计
          </text>
        </view>

        <view class="feature-edit-sheet__rule">未核实请选「未登记」；选「未登记」时不填写数量与备注。</view>
        <text v-if="activeDraft.fieldError || panelError" class="feature-edit-sheet__error">
          {{ activeDraft.fieldError || panelError }}
        </text>
        <view class="feature-edit-sheet__meta">
          <text>{{ formatVerifiedAt(activeDraft.verified_at) }}</text>
          <text v-if="activeDraft.verified_by_name">核实人：{{ activeDraft.verified_by_name }}</text>
        </view>

        <AppButton
          class="feature-edit-sheet__save"
          :loading="savingItem"
          :disabled="savingItem"
          data-testid="room-feature-save-item"
          @click="saveActiveItem"
        >
          {{ savingItem ? "正在保存…" : "保存这一项" }}
        </AppButton>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.room-features {
  display: flex;
  padding: $spacing-3 0;
  flex-direction: column;
  gap: $spacing-2;
  border-top: 2rpx solid $color-border;
}

.room-features__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: $spacing-1;
}

.room-features__heading > view {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: $spacing-half;
}

.room-features__eyebrow {
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
  letter-spacing: 2rpx;
}

.room-features__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 800;
}

.room-features__progress {
  padding: $spacing-half $spacing-1;
  color: $color-text-secondary;
  font-size: $font-caption;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
  white-space: nowrap;
}

.feature-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16rpx;
  padding: 24rpx 28rpx 28rpx;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: $radius-card;
  box-shadow: $shadow-card;
}

@media (max-width: 360px) {
  .feature-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.feature-cell {
  display: flex;
  min-height: 128rpx;
  padding: 20rpx 12rpx 16rpx;
  align-items: center;
  justify-content: space-between;
  flex-direction: column;
  gap: 14rpx;
  text-align: center;
  background: #fff;
  border: 2rpx solid $color-border-subtle;
  border-radius: 20rpx;
}

.feature-cell--clickable:active {
  background: $color-surface-subtle;
}

.feature-cell__label {
  font-size: 24rpx;
  font-weight: 700;
  line-height: 1.25;
  white-space: nowrap;
}

.feature-cell__tag {
  display: inline-flex;
  align-items: center;
  gap: 4rpx;
  height: 44rpx;
  padding: 0 18rpx;
  border-radius: 999rpx;
  font-size: 21rpx;
  font-weight: 800;
  white-space: nowrap;
}

.feature-cell__tag--unregistered {
  color: #6e625d;
  background: #f4f5f7;
  border: 2rpx solid #e8eaee;
}

.feature-cell__tag--none {
  color: #13783a;
  background: #e8f6ee;
  border: 2rpx solid #bfe3cd;
}

.feature-cell__tag--present {
  color: $color-primary-text;
  background: $color-primary-soft;
  border: 2rpx solid $color-primary-border;
}

.feature-cell__note-dot {
  width: 12rpx;
  height: 12rpx;
  background: $color-primary;
  border-radius: 50%;
}

.feature-cell__arrow {
  color: inherit;
  opacity: 0.7;
  font-size: 21rpx;
  line-height: 1;
}

.feature-grid__hint {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}

.feature-edit-sheet,
.feature-edit-sheet__backdrop {
  position: fixed;
  z-index: 20;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
}

.feature-edit-sheet__backdrop {
  background: rgba(45, 24, 18, 0.42);
}

.feature-edit-sheet__panel {
  position: fixed;
  z-index: 21;
  top: auto;
  right: 0;
  bottom: 0;
  left: 0;
  max-height: 70vh;
  padding: 8rpx 28rpx 40rpx;
  overflow-y: auto;
  background: #fffaf7;
  border-radius: 40rpx 40rpx 0 0;
  box-shadow: 0 -8rpx 30rpx rgba(75, 39, 28, 0.18);
}

.feature-edit-sheet__bar {
  width: 80rpx;
  height: 8rpx;
  margin: 12rpx auto 20rpx;
  background: #e0d3ca;
  border-radius: $radius-pill;
}

.feature-edit-sheet__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 0 8rpx;
}

.feature-edit-sheet__title {
  color: $color-text-primary;
  font-size: $font-title-small;
  font-weight: 800;
}

.feature-edit-sheet__cancel {
  color: $color-text-secondary;
  font-size: $font-small;
  line-height: 44rpx;
}

.feature-edit-sheet__desc {
  display: block;
  padding: 10rpx 8rpx 0;
  color: $color-text-secondary;
  font-size: 23rpx;
  line-height: 36rpx;
}

.feature-edit-sheet__picks {
  display: flex;
  gap: 16rpx;
  padding: 26rpx 8rpx 0;
}

.feature-edit-sheet__pick {
  flex: 1;
  height: 76rpx;
  color: $color-text-secondary;
  font-size: 26rpx;
  font-weight: 800;
  line-height: 72rpx;
  text-align: center;
  background: $color-surface;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.feature-edit-sheet__pick--on {
  color: $color-primary-text;
  background: $color-primary-soft;
  border-color: $color-primary;
}

.feature-edit-sheet__quantity {
  display: flex;
  padding: 30rpx 8rpx 0;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
}

.feature-edit-sheet__quantity-label {
  color: $color-text-primary;
  font-size: 25rpx;
  font-weight: 700;
}

.feature-edit-sheet__stepper {
  display: flex;
  height: 72rpx;
  align-items: center;
  overflow: hidden;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.feature-edit-sheet__stepper-button {
  width: 76rpx;
  color: $color-primary-text;
  font-size: 32rpx;
  font-weight: 700;
  line-height: 68rpx;
  text-align: center;
}

.feature-edit-sheet__stepper-button--disabled {
  color: $color-text-tertiary;
  opacity: 0.5;
}

.feature-edit-sheet__stepper-value {
  flex: 0 0 96rpx;
  width: 96rpx;
  min-height: 68rpx;
  padding: 0 8rpx;
  color: $color-text-primary;
  font-size: 27rpx;
  font-weight: 800;
  text-align: center;
  border-right: 2rpx solid #f2e6de;
  border-left: 2rpx solid #f2e6de;
}

.feature-edit-sheet__note {
  display: flex;
  padding: 30rpx 8rpx 0;
  flex-direction: column;
  gap: 14rpx;
}

.feature-edit-sheet__note-label {
  color: $color-text-primary;
  font-size: 25rpx;
  font-weight: 700;
}

.feature-edit-sheet__note-control {
  width: 100%;
  min-height: 116rpx;
  padding: 18rpx 22rpx;
  color: $color-text-primary;
  font-size: 25rpx;
  line-height: 40rpx;
  background: #fcfaf8;
  border: 2rpx solid $color-border;
  border-radius: 20rpx;
}

.feature-edit-sheet__note-help,
.feature-edit-sheet__meta,
.feature-edit-sheet__rule {
  color: $color-text-secondary;
  font-size: $font-caption;
  line-height: 34rpx;
}

.feature-edit-sheet__rule {
  margin-top: 26rpx;
  padding: 18rpx 22rpx;
  background: #f7f2ee;
  border-radius: 18rpx;
}

.feature-edit-sheet__error {
  display: block;
  margin-top: 18rpx;
  color: $color-error;
  font-size: $font-small;
  font-weight: 700;
}

.feature-edit-sheet__meta {
  display: flex;
  margin-top: 22rpx;
  padding: 0 8rpx;
  flex-wrap: wrap;
  gap: 0 $spacing-2;
}

.feature-edit-sheet__save {
  width: 100%;
  margin-top: 30rpx;
  height: 88rpx;
}

</style>
