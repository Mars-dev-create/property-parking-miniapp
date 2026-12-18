import { ref } from "vue";
import { defineStore } from "pinia";

import type {
  AssetStatus,
  FeeSummaryStatus,
  ParkingDisplayStatus,
  ParkingLocationType,
  ShopOperationStatus,
} from "@/domain/assets/types";

export const useAssetFilterStore = defineStore("asset-filters", () => {
  const shopBuildingId = ref<string | undefined>();
  const shopOperationStatus = ref<ShopOperationStatus | undefined>();
  const shopAssetStatus = ref<AssetStatus | undefined>();
  const shopFeeStatus = ref<FeeSummaryStatus | undefined>();
  const parkingLocationType = ref<ParkingLocationType | undefined>();
  const parkingLedgerStatus = ref<AssetStatus | undefined>();
  const parkingFloorNo = ref<string | undefined>();
  const parkingZoneCode = ref<string | undefined>();
  const parkingDisplayStatus = ref<ParkingDisplayStatus | undefined>();

  function resetShopFilters() {
    shopBuildingId.value = undefined;
    shopOperationStatus.value = undefined;
    shopAssetStatus.value = undefined;
    shopFeeStatus.value = undefined;
  }

  function resetParkingFilters() {
    parkingLocationType.value = undefined;
    parkingLedgerStatus.value = undefined;
    parkingFloorNo.value = undefined;
    parkingZoneCode.value = undefined;
    parkingDisplayStatus.value = undefined;
  }

  return {
    shopBuildingId,
    shopOperationStatus,
    shopAssetStatus,
    shopFeeStatus,
    parkingLocationType,
    parkingLedgerStatus,
    parkingFloorNo,
    parkingZoneCode,
    parkingDisplayStatus,
    resetShopFilters,
    resetParkingFilters,
  };
});
