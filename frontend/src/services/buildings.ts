import { request } from "@/api/request";

export type BuildingStatus = "active";
export type LivingStatus =
  | "unknown"
  | "long_stay"
  | "vacation"
  | "rented"
  | "awaiting_rental"
  | "vacant"
  | "delivered"
  | "undelivered"
  | "renovating";
export type UsagePurpose = "unknown" | "self_use" | "investment" | "tenant_use";
export type CustomerType = "A" | "B" | "C" | "D";
export type SubjectType = "individual" | "organization";
export type SubjectContactLabel = "mobile" | "home" | "work" | "other";
export type RoomSubjectRelationType =
  | "primary_owner"
  | "co_owner"
  | "tenant"
  | "operator"
  | "user"
  | "contact";
export type PlateColor =
  | "blue"
  | "yellow"
  | "green"
  | "white"
  | "black"
  | "other";
export type VehicleType = "small_car" | "large_car" | "motorcycle" | "other";
export type RoomVehicleRelationType = "resident" | "tenant" | "visitor" | "other";
export type RoomOwnerRegistrationStatus = "registered" | "not_registered";
export type RoomBillingStatus =
  | "not_created"
  | "unpaid"
  | "partially_paid"
  | "overdue"
  | "paid";
export type RoomFeatureCode =
  | "elderly"
  | "child"
  | "disabled"
  | "party_member"
  | "low_income_household"
  | "pet"
  | "pet_cat"
  | "pet_dog"
  | "pet_other"
  | "for_sale"
  | "vehicle";
export type RoomFeatureGroup = "people" | "pets" | "household";
export type RoomFeatureValueKind = "quantity" | "flag";
export type RoomFeaturePresence = "unregistered" | "none" | "present";
export type FloorUsage =
  | "residential"
  | "commercial"
  | "refuge"
  | "equipment"
  | "lobby"
  | "other";
export type NumberingStyle = "floor_dash_sequence" | "floor_sequence";

export type BuildingUnitInput = {
  unit_no: number;
  name: string;
  default_rooms_per_floor?: number | null;
};

export type FloorOverrideInput = {
  unit_no?: number | null;
  start_floor: number;
  end_floor: number;
  usage: FloorUsage;
  rooms_per_floor?: number | null;
  room_numbers?: string[];
  numbering_style?: NumberingStyle | null;
};

export type BuildingPlanInput = {
  name: string;
  start_floor: number;
  highest_floor: number;
  default_rooms_per_floor: number;
  numbering_style: NumberingStyle;
  skipped_floors: number[];
  excluded_room_numbers?: string[];
  units: BuildingUnitInput[];
  floor_overrides: FloorOverrideInput[];
};

export type CreateBuildingInput = BuildingPlanInput & {
  preview_fingerprint: string;
};

export type PreviewRoomData = {
  room_no: string;
  display_name: string;
};

export type PreviewFloorData = {
  floor_no: string | number;
  floor_label: string;
  usage: FloorUsage;
  rooms: PreviewRoomData[];
};

export type PreviewUnitData = {
  unit_no: number;
  name: string;
  room_count: number;
  floors: PreviewFloorData[];
};

export type BuildingPreviewData = {
  preview_fingerprint: string;
  unit_count: number;
  floor_count: number;
  unit_floor_count: number;
  room_count: number;
  residential_room_count: number;
  non_residential_space_count: number;
  special_floor_count: number;
  units: PreviewUnitData[];
  warnings: string[];
};

export type CreateBuildingData = {
  building_id: string;
  tenant_id: string;
  community_id: string;
  name: string;
  status: "active";
  unit_count: number;
  floor_count: number;
  room_count: number;
  special_floor_count: number;
  idempotency_replayed: boolean;
};

export type BuildingListItem = {
  building_id: string;
  name: string;
  status: BuildingStatus;
  unit_count: number;
  room_count: number;
  completeness_status: "incomplete";
  overdue_count: number;
  version: number;
};

export type BuildingListData = {
  items: BuildingListItem[];
  next_cursor: string | null;
  has_more: boolean;
};

export type BuildingListFilters = {
  cursor?: string;
  page_size?: number;
  query?: string;
  overdue_only?: boolean;
  building_id?: string;
};

export type BuildingUnit = {
  unit_id: string;
  unit_no: number;
  name: string;
  status: BuildingStatus;
  room_count: number;
};

export type BuildingGeneration = {
  version: 2;
  mode: "rules" | "explicit";
  start_floor: number;
  highest_floor: number;
  default_rooms_per_floor: number;
  numbering_style: NumberingStyle;
  skipped_floors: number[];
  excluded_room_numbers?: string[];
  units: BuildingUnitInput[];
  floor_overrides: FloorOverrideInput[];
};

export type BuildingDetail = {
  building_id: string;
  tenant_id: string;
  community_id: string;
  name: string;
  status: BuildingStatus;
  version: number;
  unit_count: number;
  floor_count: number;
  room_count: number;
  generation: BuildingGeneration;
  units: BuildingUnit[];
};

export type UpdateBuildingInput = {
  name: string;
  version: number;
};

export type BuildingDeleteInput = {
  version: number;
  reason?: string;
};

export type CreateBuildingUnitInput = {
  name: string;
  version: number;
};

export type UpdateBuildingUnitInput = {
  name: string;
  version: number;
};

export type BuildingUnitMutationData = {
  building_id: string;
  unit_id: string;
  unit_no: number;
  name: string;
  version: number;
  idempotency_replayed: boolean;
};

export type CreateUnitRoomInput = {
  /** 请求侧统一传字符串：J、3A、夹层都要能提交。 */
  floor_no: string;
  room_no: string;
  version: number;
};

export type CreatedRoomData = {
  room_id: string;
  building_id: string;
  unit_id: string;
  floor_no: string | number;
  room_no: string;
  display_name: string;
  building_version: number;
  idempotency_replayed: boolean;
};

export type DeleteRoomInput = {
  version: number;
};

export type RoomDeletedData = {
  room_id: string;
  building_id: string;
  unit_id: string;
  building_version: number;
  deleted: true;
  idempotency_replayed: boolean;
};

export type BuildingMutationData = {
  building_id: string;
  name: string;
  status: BuildingStatus;
  version: number;
  idempotency_replayed: boolean;
};

export type BuildingDeletedData = {
  building_id: string;
  deleted: true;
  idempotency_replayed: boolean;
};

export type RoomGridItemData = {
  room_id: string;
  floor_no: string | number;
  room_no: string;
  display_name: string;
  status: BuildingStatus;
  living_status: LivingStatus;
  owner_registration_status: RoomOwnerRegistrationStatus;
  billing_year: number;
  billing_status: RoomBillingStatus;
  is_overdue?: boolean;
  customer_type?: CustomerType | null;
  customer_nature_score?: number | null;
  feature_summary?: RoomFeatureGridSummaryItem[] | null;
  feature_extra_count?: number;
  version: number;
};

export type RoomFeatureGridSummaryItem = {
  code: RoomFeatureCode;
  label: string;
  quantity: number | null;
  unit: string | null;
};

export type UnitRoomListData = {
  unit_id: string;
  unit_no: number;
  unit_name: string;
  building_id: string;
  items: RoomGridItemData[];
  total: number;
};

export type RoomDetailData = {
  room_id: string;
  tenant_id: string;
  community_id: string;
  building_id: string;
  building_name: string;
  unit_id: string;
  unit_no: number;
  unit_name: string;
  floor_no: string | number;
  room_no: string;
  display_name: string;
  status: BuildingStatus;
  version: number;
  area_sqm: string | null;
  living_status: LivingStatus;
  room_tags: string[];
  usage_purpose: UsagePurpose;
  customer_nature_score: number | null;
  customer_type: CustomerType | null;
  property_fee_mode: "prepay" | "arrears";
  property_fee_months: number;
  property_fee_monthly_fee: string;
  property_fee_period_start: string | null;
  property_fee_period_end: string | null;
  move_in_date: string | null;
  resident_count: number | null;
  owner_voice: string;
};

export type UpdateRoomInput = {
  version: number;
  room_no?: string;
  /** 显示名允许自定义：楼层不是标准 4 层制时（如 3A01），自动拼出的 "3-3A01" 不符合现场习惯。 */
  display_name?: string;
  area_sqm?: string | null;
  living_status?: LivingStatus;
  room_tags?: string[];
  usage_purpose?: UsagePurpose;
  customer_nature_score?: number | null;
  customer_type?: CustomerType | null;
  property_fee_mode?: "prepay" | "arrears";
  property_fee_months?: number;
  property_fee_monthly_fee?: string;
  property_fee_period_start?: string | null;
  property_fee_period_end?: string | null;
  move_in_date?: string | null;
  resident_count?: number | null;
  owner_voice?: string;
};

export type RoomPropertyFeeYearData = {
  year_id: string;  room_id: string;
  year: number;
  amount: string;
  version: number;
};

export type RoomPropertyFeeYearsData = {
  room_id: string;
  items: RoomPropertyFeeYearData[];
  total: number;
  idempotency_replayed?: boolean;
};

// ---- 沟通记录 ----

export type RoomCommunicationLogData = {
  log_id: string;
  room_id: string;
  content: string;
  operator_member_id: string;
  operator_name: string;
  occurred_at: string;
  created_at: string;
};

export type RoomCommunicationLogListData = {
  room_id: string;
  items: RoomCommunicationLogData[];
  total: number;
};

export type CreateRoomCommunicationLogInput = {
  content: string;
  occurred_at?: string | null;
};

export type UpdateRoomPropertyFeeYearsInput = {
  years: Array<{
    year: number;
    amount: string;
  }>;
};

export type RoomFeatureItemData = {
  code: RoomFeatureCode;
  label: string;
  group: RoomFeatureGroup;
  value_kind: RoomFeatureValueKind;
  unit: string | null;
  definition: string;
  display_order: number;
  grid_visible: boolean;
  presence: RoomFeaturePresence;
  quantity: number | null;
  flag_value: boolean | null;
  has_note: boolean;
  note: string | null;
  verified_at: string | null;
  verified_by_member_id: string | null;
  verified_by_name: string | null;
  version: number;
};

export type RoomFeaturesListData = {
  room_id: string;
  items: RoomFeatureItemData[];
  total: number;
};

export type UpdateRoomFeatureItemInput = {
  code: RoomFeatureCode;
  version: number;
  presence: RoomFeaturePresence;
  quantity: number | null;
  flag_value: boolean | null;
  note: string | null;
};

export type UpdateRoomFeaturesInput = {
  items: UpdateRoomFeatureItemInput[];
};

export type UpdatedRoomFeatureItemData = {
  code: RoomFeatureCode;
  presence: RoomFeaturePresence;
  quantity: number | null;
  flag_value: boolean | null;
  has_note: boolean;
  verified_at: string | null;
  verified_by_member_id: string | null;
  version: number;
};

export type RoomFeaturesUpdatedData = {
  room_id: string;
  items: UpdatedRoomFeatureItemData[];
  total: number;
  idempotency_replayed: boolean;
};

export type SubjectContactInput = {
  value: string;
  contact_type: "phone";
  label: SubjectContactLabel;
  is_primary: boolean;
};

export type NewSubjectInput = {
  subject_type: SubjectType;
  individual_name?: string | null;
  organization_name?: string | null;
  credit_code?: string | null;
  /** 身份证 18 位，仅 individual 主体可填；服务端加密存储。 */
  id_card?: string | null;
  contacts: SubjectContactInput[];
  note?: string | null;
};

export type SubjectContactData = {
  contact_id: string;
  contact_type: "phone";
  label: SubjectContactLabel;
  is_primary: boolean;
  display_value: string;
  full_value: string | null;
};

export type SubjectAssetData = {
  asset_type: "room" | "shop" | "parking";
  asset_id: string;
  asset_label: string;
  binding_id: string;
  relation_type: RoomSubjectRelationType | "owner" | "tenant" | "operator" | "contact";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
};

export type SubjectData = {
  subject_id: string;
  tenant_id: string;
  subject_type: SubjectType;
  display_name: string;
  individual_name: string | null;
  organization_name: string | null;
  display_credit_code: string | null;
  full_credit_code: string | null;
  /** 身份证脱敏值，如 3301**********1234。 */
  display_id_card?: string | null;
  /** 身份证明文，仅 include_sensitive=true 且调用者有 building.write 时返回。 */
  full_id_card?: string | null;
  status: "active" | "inactive";
  version: number;
  contacts: SubjectContactData[];
  assets: SubjectAssetData[];
  has_note: boolean;
  note: string | null;
  idempotency_replayed: boolean;
};

export type RoomSubjectBindingData = {
  binding_id: string;
  room_id: string;
  subject: SubjectData;
  relation_type: RoomSubjectRelationType;
  source: "manual" | "import" | "invitation" | "self_claim";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
  version: number;
  idempotency_replayed: boolean;
};

export type RoomSubjectsListData = {
  room_id: string;
  items: RoomSubjectBindingData[];
  total: number;
};

export type SubjectSearchItemData = {
  subject: SubjectData;
  asset_labels: string[];
};

export type SubjectSearchInput = {
  name?: string;
  phone?: string;
  credit_code?: string;
  subject_type?: SubjectType;
  cursor?: string;
  page_size?: number;
};

export type SubjectSearchData = {
  items: SubjectSearchItemData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type BindRoomSubjectInput =
  | {
      subject_id: string;
      relation_type: RoomSubjectRelationType;
      source: "manual";
    }
  | {
      subject: NewSubjectInput;
      relation_type: RoomSubjectRelationType;
      source: "manual";
    };

export type UpdateSubjectInput = {
  version: number;
  individual_name?: string | null;
  organization_name?: string | null;
  credit_code?: string | null;
  /** 身份证：传 null 表示清除，传值表示覆盖保存。 */
  id_card?: string | null;
  contacts: SubjectContactInput[];
  note: string | null;
};

export type UpdateRoomSubjectBindingInput = {
  version: number;
  relation_type: RoomSubjectRelationType;
};

export type UnbindRoomSubjectInput = {
  version: number;
  reason: string;
};

export type RoomSubjectUnboundData = {
  binding_id: string;
  room_id: string;
  subject_id: string;
  status: "inactive";
  ended_at: string;
  version: number;
  idempotency_replayed: boolean;
};

export type NewVehicleInput = {
  plate_number: string;
  plate_color: PlateColor;
  vehicle_type: VehicleType;
  brand?: string | null;
};

export type VehicleData = {
  vehicle_id: string;
  tenant_id: string;
  display_plate_number: string;
  full_plate_number: string | null;
  plate_color: PlateColor;
  vehicle_type: VehicleType;
  brand: string | null;
  status: "active" | "inactive";
  version: number;
};

export type RoomVehicleBindingData = {
  binding_id: string;
  room_id: string;
  vehicle: VehicleData;
  relation_type: RoomVehicleRelationType;
  source: "manual";
  status: "active" | "inactive";
  started_at: string;
  ended_at: string | null;
  version: number;
  idempotency_replayed: boolean;
};

export type RoomVehiclesListData = {
  room_id: string;
  items: RoomVehicleBindingData[];
  total: number;
};

export type VehicleSearchItemData = {
  vehicle: VehicleData;
  room_labels: string[];
};

export type VehicleSearchInput = {
  plate_number?: string;
  brand?: string;
  cursor?: string;
  page_size?: number;
};

export type VehicleSearchData = {
  items: VehicleSearchItemData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type BindRoomVehicleInput =
  | {
      vehicle_id: string;
      relation_type: RoomVehicleRelationType;
      source: "manual";
    }
  | {
      vehicle: NewVehicleInput;
      relation_type: RoomVehicleRelationType;
      source: "manual";
    };

export type UnbindRoomVehicleInput = {
  version: number;
  reason: string;
};

export type RoomVehicleUnboundData = {
  binding_id: string;
  room_id: string;
  vehicle_id: string;
  status: "inactive";
  ended_at: string;
  version: number;
  idempotency_replayed: boolean;
};

export async function listBuildings(
  filters: BuildingListFilters = {},
): Promise<BuildingListData> {
  const query = [
    filters.cursor ? `cursor=${encodeURIComponent(filters.cursor)}` : "",
    `page_size=${filters.page_size ?? 20}`,
    filters.query ? `query=${encodeURIComponent(filters.query)}` : "",
    filters.overdue_only ? "overdue_only=true" : "",
    filters.building_id
      ? `building_id=${encodeURIComponent(filters.building_id)}`
      : "",
  ]
    .filter(Boolean)
    .join("&");
  const response = await request<BuildingListData>({ path: `/buildings?${query}` });
  return response.data;
}

export async function createBuilding(
  input: CreateBuildingInput,
): Promise<CreateBuildingData> {
  const response = await request<CreateBuildingData>({
    path: "/buildings",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function previewBuilding(
  input: BuildingPlanInput,
): Promise<BuildingPreviewData> {
  const response = await request<BuildingPreviewData>({
    path: "/buildings/actions/preview",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function getBuilding(buildingId: string): Promise<BuildingDetail> {
  const response = await request<BuildingDetail>({
    path: `/buildings/${buildingId}`,
  });
  return response.data;
}

export async function updateBuilding(
  buildingId: string,
  input: UpdateBuildingInput,
): Promise<BuildingMutationData> {
  const response = await request<BuildingMutationData>({
    path: `/buildings/${buildingId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function createBuildingUnit(
  buildingId: string,
  input: CreateBuildingUnitInput,
): Promise<BuildingUnitMutationData> {
  const response = await request<BuildingUnitMutationData>({
    path: `/buildings/${buildingId}/units`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateBuildingUnit(
  unitId: string,
  input: UpdateBuildingUnitInput,
): Promise<BuildingUnitMutationData> {
  const response = await request<BuildingUnitMutationData>({
    path: `/units/${unitId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function createUnitRoom(
  unitId: string,
  input: CreateUnitRoomInput,
): Promise<CreatedRoomData> {
  const response = await request<CreatedRoomData>({
    path: `/units/${unitId}/rooms`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deleteRoom(
  roomId: string,
  input: DeleteRoomInput,
): Promise<RoomDeletedData> {
  const response = await request<RoomDeletedData>({
    path: `/rooms/${roomId}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function deleteBuilding(
  buildingId: string,
  input: BuildingDeleteInput,
): Promise<BuildingDeletedData> {
  const response = await request<BuildingDeletedData>({
    path: `/buildings/${buildingId}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function listUnitRooms(
  unitId: string,
  includeFeatures = false,
): Promise<UnitRoomListData> {
  const suffix = includeFeatures ? "?include_features=true" : "";
  const response = await request<UnitRoomListData>({
    path: `/units/${unitId}/rooms${suffix}`,
  });
  return response.data;
}

export async function getRoom(roomId: string): Promise<RoomDetailData> {
  const response = await request<RoomDetailData>({ path: `/rooms/${roomId}` });
  return response.data;
}

export async function updateRoom(
  roomId: string,
  input: UpdateRoomInput,
): Promise<RoomDetailData> {
  const response = await request<RoomDetailData>({
    path: `/rooms/${roomId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function listRoomPropertyFeeYears(
  roomId: string,
): Promise<RoomPropertyFeeYearsData> {
  const response = await request<RoomPropertyFeeYearsData>({
    path: `/rooms/${roomId}/property-fee-years`,
  });
  return response.data;
}

// ---- 沟通记录：每条独立落库，不再拼进 rooms.owner_voice 的 500 字字段 ----

export async function listRoomCommunications(
  roomId: string,
): Promise<RoomCommunicationLogListData> {
  const response = await request<RoomCommunicationLogListData>({
    path: `/rooms/${roomId}/communications`,
  });
  return response.data;
}

export async function createRoomCommunicationLog(
  roomId: string,
  input: CreateRoomCommunicationLogInput,
): Promise<RoomCommunicationLogData> {
  const response = await request<RoomCommunicationLogData>({
    path: `/rooms/${roomId}/communications`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function deleteRoomCommunicationLog(
  roomId: string,
  logId: string,
): Promise<RoomCommunicationLogData> {
  const response = await request<RoomCommunicationLogData>({
    path: `/rooms/${roomId}/communications/${logId}`,
    method: "DELETE",
  });
  return response.data;
}

export async function updateRoomPropertyFeeYears(
  roomId: string,
  input: UpdateRoomPropertyFeeYearsInput,
): Promise<RoomPropertyFeeYearsData> {
  const response = await request<RoomPropertyFeeYearsData>({
    path: `/rooms/${roomId}/property-fee-years`,
    method: "PUT",
    data: input,
  });
  return response.data;
}

export async function listRoomFeatures(
  roomId: string,
  includeSensitive = false,
): Promise<RoomFeaturesListData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<RoomFeaturesListData>({
    path: `/rooms/${roomId}/features${suffix}`,
  });
  return response.data;
}

export async function updateRoomFeatures(
  roomId: string,
  input: UpdateRoomFeaturesInput,
): Promise<RoomFeaturesUpdatedData> {
  const response = await request<RoomFeaturesUpdatedData>({
    path: `/rooms/${roomId}/features`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function listRoomSubjects(
  roomId: string,
  includeSensitive = false,
): Promise<RoomSubjectsListData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<RoomSubjectsListData>({
    path: `/rooms/${roomId}/subjects${suffix}`,
  });
  return response.data;
}

export async function bindRoomSubject(
  roomId: string,
  input: BindRoomSubjectInput,
): Promise<RoomSubjectBindingData> {
  const response = await request<RoomSubjectBindingData>({
    path: `/rooms/${roomId}/subjects`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateRoomSubjectBinding(
  roomId: string,
  bindingId: string,
  input: UpdateRoomSubjectBindingInput,
): Promise<RoomSubjectBindingData> {
  const response = await request<RoomSubjectBindingData>({
    path: `/rooms/${roomId}/subjects/${bindingId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function unbindRoomSubject(
  roomId: string,
  bindingId: string,
  input: UnbindRoomSubjectInput,
): Promise<RoomSubjectUnboundData> {
  const response = await request<RoomSubjectUnboundData>({
    path: `/rooms/${roomId}/subjects/${bindingId}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}

export async function getSubject(
  subjectId: string,
  includeSensitive = false,
): Promise<SubjectData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<SubjectData>({
    path: `/subjects/${subjectId}${suffix}`,
  });
  return response.data;
}

export async function searchSubjects(
  input: SubjectSearchInput,
): Promise<SubjectSearchData> {
  const response = await request<SubjectSearchData>({
    path: "/subjects/actions/search",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function updateSubject(
  subjectId: string,
  input: UpdateSubjectInput,
): Promise<SubjectData> {
  const response = await request<SubjectData>({
    path: `/subjects/${subjectId}`,
    method: "PATCH",
    data: input,
  });
  return response.data;
}

export async function listRoomVehicles(
  roomId: string,
  includeSensitive = false,
): Promise<RoomVehiclesListData> {
  const suffix = includeSensitive ? "?include_sensitive=true" : "";
  const response = await request<RoomVehiclesListData>({
    path: `/rooms/${roomId}/vehicles${suffix}`,
  });
  return response.data;
}

export async function searchVehicles(
  input: VehicleSearchInput,
): Promise<VehicleSearchData> {
  const response = await request<VehicleSearchData>({
    path: "/vehicles/actions/search",
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function bindRoomVehicle(
  roomId: string,
  input: BindRoomVehicleInput,
): Promise<RoomVehicleBindingData> {
  const response = await request<RoomVehicleBindingData>({
    path: `/rooms/${roomId}/vehicles`,
    method: "POST",
    data: input,
  });
  return response.data;
}

export async function unbindRoomVehicle(
  roomId: string,
  bindingId: string,
  input: UnbindRoomVehicleInput,
): Promise<RoomVehicleUnboundData> {
  const response = await request<RoomVehicleUnboundData>({
    path: `/rooms/${roomId}/vehicles/${bindingId}`,
    method: "DELETE",
    data: input,
  });
  return response.data;
}
