<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";

import ParkingSubjectSection from "@/pages/parking-extra/components/ParkingSubjectsSection.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { getParkingDisplayStatus } from "@/domain/assets/rules";
import { PARKING_DISPLAY_LABELS, parkingSpaceGradeLabel } from "@/domain/assets/presentation";
import type { ParkingSpace } from "@/domain/assets/types";
import { useAssetRepository } from "@/composables/useAssetRepository";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { useVipAccess } from "@/composables/useVipAccess";
import { getAssetErrorMessage } from "@/domain/assets/errors";
import {
  listParkingSubjects,
  type ParkingSubjectBindingData,
  type ParkingSubjectRelationType,
} from "@/services/parking";
import { useAssetContextStore } from "@/stores/asset-context";

useProtectedPage();
const { repository } = useAssetRepository();
const contextStore = useAssetContextStore();
const vip = useVipAccess();
const spaceId = ref("");
const space = ref<ParkingSpace>();
const loadError = ref("");
const subjects = ref<ParkingSubjectBindingData[]>([]);
const initialRelation = ref<ParkingSubjectRelationType>("owner");
const openRegistrationOnLoad = ref(false);
const registrationRouteKey = ref("");
const subjectsSection = ref<{
  openCreate: (relationType?: ParkingSubjectRelationType) => void;
} | null>(null);

const canEditRelationships = () =>
  Boolean(space.value) && contextStore.can("parking.write") && vip.can("parking.write");

async function openSubjectRegistrationIfRequested() {
  if (!openRegistrationOnLoad.value) return;
  for (let attempt = 0; attempt < 10 && !subjectsSection.value; attempt += 1) {
    await nextTick();
    await new Promise((resolve) => setTimeout(resolve, 120));
  }
  if (!subjectsSection.value) return;
  subjectsSection.value.openCreate(initialRelation.value);
  openRegistrationOnLoad.value = false;
}

const ledgerName = ref("");
/** 车位号跨车库会重号：这一页也要自己说明属于哪个车库。 */
const heroMeta = computed(() => {
  const current = space.value;
  return [current ? parkingSpaceGradeLabel(current) : "", ledgerName.value, "主体信息"]
    .filter(Boolean)
    .join(" · ");
});

const displayStatus = computed(() =>
  space.value ? getParkingDisplayStatus(space.value) : "vacant",
);
const displayStatusLabel = computed(() => PARKING_DISPLAY_LABELS[displayStatus.value]);

function clearSpaceView() {
  space.value = undefined;
  subjects.value = [];
  ledgerName.value = "";
}

async function load() {
  loadError.value = "";
  if (!spaceId.value) {
    clearSpaceView();
    loadError.value = "缺少车位编号，无法加载主体信息";
    return;
  }
  let current: ParkingSpace;
  try {
    current = await repository.value.getParkingSpace(spaceId.value);
  } catch (error) {
    // 主体页首先要有车位；主体列表失败只影响列表，不应把整页清空。
    clearSpaceView();
    loadError.value = getAssetErrorMessage(error);
    return;
  }
  space.value = current;
  if (current.ledgerId) {
    try {
      const ledger = await repository.value.getParkingLedger(current.ledgerId);
      ledgerName.value = ledger.ledgerName;
    } catch {
      ledgerName.value = "";
    }
  }
  await openSubjectRegistrationIfRequested();
  try {
    const currentSubjects = await listParkingSubjects(current.ledgerId, current.id);
    subjects.value = currentSubjects.items;
  } catch {
    subjects.value = [];
  }
}

function syncRouteOptions(query?: { id?: unknown; relation?: unknown }) {
  const pages = getCurrentPages();
  const current = pages[pages.length - 1] as
    | { options?: { id?: unknown; relation?: unknown } }
    | undefined;
  const options = query ?? current?.options;
  const nextSpaceId = typeof options?.id === "string" ? options.id : "";
  if (!nextSpaceId) return;
  const nextRelation =
    options?.relation === "owner" || options?.relation === "tenant"
      ? options.relation
      : null;
  const nextRouteKey = `${nextSpaceId}:${nextRelation ?? ""}`;
  spaceId.value = nextSpaceId;
  if (nextRouteKey === registrationRouteKey.value) return;
  registrationRouteKey.value = nextRouteKey;
  initialRelation.value = nextRelation ?? "owner";
  openRegistrationOnLoad.value = nextRelation !== null;
}

onLoad((query) => {
  syncRouteOptions(query);
});
onShow(async () => {
  syncRouteOptions();
  await vip.refresh();
  await load();
});

function handleRelationshipSuccess(message: string) {
  uni.showToast({ title: message, icon: "success" });
}
</script>

<template>
  <view v-if="space" class="asset-page">
    <view class="subject-page-hero">
      <view class="subject-page-hero__body">
        <text class="subject-page-hero__no">{{ space.spaceNo }}</text>
        <text class="subject-page-hero__meta">{{ heroMeta }}</text>
        <view class="subject-page-hero__pills">
          <text class="subject-page-hero__pill">{{ displayStatusLabel }}</text>
        </view>
      </view>
      <AppIcon class="subject-page-hero__mark" name="car" tone="white" :size="120" decorative />
    </view>
    <ParkingSubjectSection
      ref="subjectsSection"
      :ledger-id="space.ledgerId"
      :space-id="space.id"
      :items="subjects"
      :editable="canEditRelationships()"
      @refresh="load"
      @success="handleRelationshipSuccess"
    />
  </view>
  <AppStatePanel
    v-else-if="loadError"
    class="asset-page"
    kind="error"
    title="车位主体加载失败"
    :description="loadError"
    action-label="重新加载"
    @action="load"
  />
  <view v-else class="asset-page">正在加载主体信息…</view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.subject-page-hero { position: relative; display: flex; margin-bottom: 18rpx; padding: 28rpx 24rpx; align-items: flex-start; justify-content: space-between; gap: $spacing-1; overflow: hidden; background: linear-gradient(135deg, #f97316 0%, #ea580c 62%, #c2410c 100%); border-radius: $radius-card; box-shadow: 0 12rpx 32rpx -18rpx rgba(194, 65, 12, 0.65); }
.subject-page-hero__body { position: relative; z-index: 1; display: flex; min-width: 0; flex-direction: column; gap: 8rpx; }
.subject-page-hero__no { color: #fff; font-size: 42rpx; font-weight: 800; letter-spacing: 1rpx; }
.subject-page-hero__meta { color: rgba(255, 255, 255, 0.88); font-size: $font-caption; line-height: 32rpx; }
.subject-page-hero__pills { display: flex; flex-wrap: wrap; gap: 8rpx; margin-top: 4rpx; }
.subject-page-hero__pill { padding: 4rpx 16rpx; color: #7c2d12; font-size: $font-caption; font-weight: 700; background: rgba(255, 255, 255, 0.92); border-radius: $radius-pill; }
.subject-page-hero__mark { position: absolute; right: -12rpx; bottom: -20rpx; opacity: 0.16; }
</style>
