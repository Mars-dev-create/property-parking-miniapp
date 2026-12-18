import type {
  CancelParkingReservationInput,
  CreateParkingBillInput,
  CreateParkingReservationInput,
  DemoDataSnapshot,
  GenerateParkingSpacesInput,
  GenerateParkingSpacesResult,
  ParkingLedger,
  ParkingLedgerListFilter,
  ParkingLedgerSummary,
  ParkingLedgerUpsertInput,
  ParkingSpace,
  ParkingSpaceListFilter,
  ParkingSpaceUpsertInput,
  ParkingBill,
  ParkingBillAction,
  ParkingPayment,
  ParkingPaymentResult,
  ParkingReservation,
  RecordParkingPaymentInput,
  ShopAsset,
  ShopListFilter,
  ShopUpsertInput,
} from "@/domain/assets/types";
import type { VipEntitlement } from "@/domain/subscription/types";

export interface AssetWriteAccessGuard {
  require(entitlement: VipEntitlement): Promise<void>;
}

export interface ShopRepository {
  listShops(filter?: ShopListFilter): Promise<ShopAsset[]>;
  getShop(id: string): Promise<ShopAsset>;
  saveShop(input: ShopUpsertInput, id?: string): Promise<ShopAsset>;
}

export interface ParkingRepository {
  listParkingLedgers(
    filter?: ParkingLedgerListFilter,
  ): Promise<ParkingLedgerSummary[]>;
  getParkingLedger(id: string): Promise<ParkingLedgerSummary>;
  saveParkingLedger(
    input: ParkingLedgerUpsertInput,
    id?: string,
  ): Promise<ParkingLedger>;
  generateParkingSpaces(
    ledgerId: string,
    input: GenerateParkingSpacesInput,
  ): Promise<GenerateParkingSpacesResult>;
  listParkingSpaces(filter: ParkingSpaceListFilter): Promise<ParkingSpace[]>;
  getParkingSpace(id: string): Promise<ParkingSpace>;
  saveParkingSpace(
    id: string,
    input: ParkingSpaceUpsertInput,
  ): Promise<ParkingSpace>;
  listParkingReservations(spaceId: string): Promise<ParkingReservation[]>;
  createParkingReservation(
    spaceId: string,
    input: CreateParkingReservationInput,
  ): Promise<ParkingReservation>;
  cancelParkingReservation(
    reservationId: string,
    input: CancelParkingReservationInput,
  ): Promise<ParkingReservation>;
  listParkingBills(spaceId: string): Promise<ParkingBill[]>;
  createParkingBill(
    spaceId: string,
    input: CreateParkingBillInput,
  ): Promise<ParkingBill>;
  transitionParkingBill(
    billId: string,
    action: ParkingBillAction,
    version: number,
    reason?: string,
  ): Promise<ParkingBill>;
  listParkingPayments(billId: string): Promise<ParkingPayment[]>;
  recordParkingPayment(
    billId: string,
    input: RecordParkingPaymentInput,
  ): Promise<ParkingPaymentResult>;
  reverseParkingPayment(
    paymentId: string,
    reason: string,
    idempotencyKey: string,
    billVersion: number,
  ): Promise<ParkingPaymentResult>;
}

export interface DemoDataRepository {
  getSnapshot(): Promise<DemoDataSnapshot>;
  resetDemoData(): Promise<void>;
}

export type AssetRepository = ShopRepository &
  ParkingRepository &
  DemoDataRepository;
