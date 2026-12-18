import { request } from "@/api/request";

export type ResidentAssetType = "property" | "shop" | "parking";

export type ResidentRoomData = {
  room_id: string;
  building_name: string;
  unit_name: string;
  display_name: string;
  relation_type: string;
  area_sqm: string | null;
  living_status: string;
  status: string;
};

export type ResidentShopData = {
  shop_id: string;
  shop_no: string;
  building_name: string | null;
  floor_no: number;
  area_sqm: string;
  operation_status: string;
  relation_type: string;
  status: string;
};

export type ResidentParkingData = {
  space_id: string;
  ledger_id: string;
  ledger_name: string;
  space_no: string;
  floor_label: string;
  zone_name: string;
  charging_enabled: boolean;
  relation_type: string;
  status: string;
};

export type ResidentVehicleData = {
  vehicle_id: string;
  plate_number: string;
  plate_color: string;
  vehicle_type: string;
  brand: string | null;
  linked_assets: string[];
};

export type ResidentBillData = {
  bill_id: string;
  asset_type: ResidentAssetType;
  asset_id: string;
  asset_label: string;
  billing_year: number;
  amount_payable_cents: number;
  amount_paid_cents: number;
  outstanding_cents: number;
  due_date: string;
  status: string;
};

export type ResidentUtilityData = {
  record_id: string;
  asset_type: ResidentAssetType;
  asset_id: string;
  asset_label: string;
  utility_type: string;
  billing_year: number;
  billing_month: number;
  usage_amount: string;
  amount_payable_cents: number;
  amount_paid_cents: number;
  outstanding_cents: number;
  due_date: string;
  status: string;
};

export type ResidentMessagePreviewData = {
  notification_id: string;
  title: string;
  content_summary: string;
  is_read: boolean;
  created_at: string;
};

export type ResidentDashboardData = {
  subject_name: string;
  rooms: ResidentRoomData[];
  shops: ResidentShopData[];
  parking_spaces: ResidentParkingData[];
  vehicles: ResidentVehicleData[];
  bills: ResidentBillData[];
  utilities: ResidentUtilityData[];
  unread_notification_count: number;
  message_preview: ResidentMessagePreviewData[];
  outstanding_cents: number;
  relationship_notice: string;
};

export async function getResidentDashboard(): Promise<ResidentDashboardData> {
  return (
    await request<ResidentDashboardData>({
      path: "/resident/dashboard",
    })
  ).data;
}
