import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import {
  bindRoomSubject,
  bindRoomVehicle,
  createBuilding,
  deleteBuilding,
  getBuilding,
  getRoom,
  getSubject,
  listBuildings,
  listRoomFeatures,
  listRoomPropertyFeeYears,
  listUnitRooms,
  listRoomSubjects,
  listRoomVehicles,
  previewBuilding,
  searchSubjects,
  searchVehicles,
  updateBuilding,
  updateSubject,
  updateRoom,
  updateRoomFeatures,
  updateRoomPropertyFeeYears,
  updateRoomSubjectBinding,
  unbindRoomSubject,
  unbindRoomVehicle,
  type CreateBuildingInput,
} from "@/services/buildings";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("buildings service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("loads the current scoped building list", async () => {
    const data = { items: [], next_cursor: null, has_more: false };
    vi.mocked(request).mockResolvedValue({ data, meta: { request_id: "list-1" } });

    await expect(
      listBuildings({
        cursor: "next-page",
        page_size: 20,
        query: " 1号 ",
        overdue_only: true,
        building_id: "building-1",
      }),
    ).resolves.toEqual(data);
    expect(request).toHaveBeenCalledWith({
      path: "/buildings?cursor=next-page&page_size=20&query=%201%E5%8F%B7%20&overdue_only=true&building_id=building-1",
    });
  });

  it("creates a building through the governed POST contract", async () => {
    const input: CreateBuildingInput = {
      name: "1号楼",
      start_floor: 1,
      highest_floor: 10,
      default_rooms_per_floor: 4,
      numbering_style: "floor_dash_sequence",
      skipped_floors: [],
      units: [{ unit_no: 1, name: "1单元" }, { unit_no: 2, name: "2单元" }],
      floor_overrides: [],
      preview_fingerprint: "a".repeat(64),
    };
    const data = {
      building_id: "building-1",
      tenant_id: "tenant-1",
      community_id: "community-1",
      name: "1号楼",
      status: "active" as const,
      unit_count: 2,
      floor_count: 10,
      room_count: 80,
      special_floor_count: 0,
      idempotency_replayed: false,
    };
    vi.mocked(request).mockResolvedValue({ data, meta: { request_id: "create-1" } });

    await expect(createBuilding(input)).resolves.toEqual(data);
    expect(request).toHaveBeenCalledWith({
      path: "/buildings",
      method: "POST",
      data: input,
    });
  });

  it("previews the final structure before create", async () => {
    const input = {
      name: "1号楼",
      start_floor: 1,
      highest_floor: 2,
      default_rooms_per_floor: 2,
      numbering_style: "floor_dash_sequence" as const,
      skipped_floors: [],
      units: [{ unit_no: 1, name: "1单元" }],
      floor_overrides: [],
    };
    vi.mocked(request).mockResolvedValue({
      data: { preview_fingerprint: "a".repeat(64), room_count: 4 },
      meta: { request_id: "preview-1" },
    });
    await previewBuilding(input);
    expect(request).toHaveBeenCalledWith({
      path: "/buildings/actions/preview",
      method: "POST",
      data: input,
    });
  });

  it("loads one building by its server identifier", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { building_id: "building-1" },
      meta: { request_id: "detail-1" },
    });

    await getBuilding("building-1");
    expect(request).toHaveBeenCalledWith({ path: "/buildings/building-1" });
  });

  it("updates a building through the PATCH contract", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { building_id: "building-1", name: "迎宾楼", status: "active", version: 2 },
      meta: { request_id: "update-1" },
    });

    await updateBuilding("building-1", { name: "迎宾楼", version: 1 });
    expect(request).toHaveBeenCalledWith({
      path: "/buildings/building-1",
      method: "PATCH",
      data: { name: "迎宾楼", version: 1 },
    });
  });

  it("deletes only through the governed DELETE contract", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { building_id: "building-1", deleted: true, idempotency_replayed: false },
      meta: { request_id: "delete-1" },
    });

    await deleteBuilding("building-1", { version: 1, reason: "删除误建草稿" });
    expect(request).toHaveBeenCalledWith({
      path: "/buildings/building-1",
      method: "DELETE",
      data: { version: 1, reason: "删除误建草稿" },
    });
  });

  it("loads and updates real room resources", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "room-1" } });

    await listUnitRooms("unit-1");
    await getRoom("room-1");
    await updateRoom("room-1", {
      version: 1,
      room_no: "01A",
      area_sqm: "98.50",
      room_tags: ["重点关注"],
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/units/unit-1/rooms" },
      { path: "/rooms/room-1" },
      {
        path: "/rooms/room-1",
        method: "PATCH",
        data: {
          version: 1,
          room_no: "01A",
          area_sqm: "98.50",
          room_tags: ["重点关注"],
        },
      },
    ]);
  });

  it("loads and updates calendar-year property fee amounts", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "years-1" } });

    await listRoomPropertyFeeYears("room-1");
    await updateRoomPropertyFeeYears("room-1", {
      years: [
        { year: 2026, amount: "3600.00" },
        { year: 2025, amount: "2400.00" },
      ],
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/rooms/room-1/property-fee-years" },
      {
        path: "/rooms/room-1/property-fee-years",
        method: "PUT",
        data: {
          years: [
            { year: 2026, amount: "3600.00" },
            { year: 2025, amount: "2400.00" },
          ],
        },
      },
    ]);
  });

  it("loads authorized grid summaries and updates room features through typed contracts", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "features-1" } });

    await listUnitRooms("unit-1", true);
    await listRoomFeatures("room-1");
    await listRoomFeatures("room-1", true);
    await updateRoomFeatures("room-1", {
      items: [
        {
          code: "elderly",
          version: 0,
          presence: "present",
          quantity: 2,
          flag_value: null,
          note: "两位老人",
        },
      ],
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/units/unit-1/rooms?include_features=true" },
      { path: "/rooms/room-1/features" },
      { path: "/rooms/room-1/features?include_sensitive=true" },
      {
        path: "/rooms/room-1/features",
        method: "PATCH",
        data: {
          items: [
            {
              code: "elderly",
              version: 0,
              presence: "present",
              quantity: 2,
              flag_value: null,
              note: "两位老人",
            },
          ],
        },
      },
    ]);
  });

  it("uses the formal room subject contracts", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "subjects-1" } });

    await listRoomSubjects("room-1");
    await listRoomSubjects("room-1", true);
    await bindRoomSubject("room-1", {
      subject: {
        subject_type: "individual",
        individual_name: "张晓敏",
        contacts: [{ value: "+8613812345678", contact_type: "phone", label: "mobile", is_primary: true }],
        note: "主业主",
      },
      relation_type: "primary_owner",
      source: "manual",
    });
    await bindRoomSubject("room-1", {
      subject_id: "subject-2",
      relation_type: "contact",
      source: "manual",
    });
    await updateRoomSubjectBinding("room-1", "binding-1", {
      version: 1,
      relation_type: "co_owner",
    });
    await getSubject("subject-1", true);
    await updateSubject("subject-1", {
      version: 2,
      individual_name: "张晓敏",
      contacts: [{ value: "+8613912345678", contact_type: "phone", label: "mobile", is_primary: true }],
      note: null,
    });
    await unbindRoomSubject("room-1", "binding-1", {
      version: 2,
      reason: "关系登记有误",
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/rooms/room-1/subjects" },
      { path: "/rooms/room-1/subjects?include_sensitive=true" },
      {
        path: "/rooms/room-1/subjects",
        method: "POST",
        data: {
          subject: {
            subject_type: "individual",
            individual_name: "张晓敏",
            contacts: [
              { value: "+8613812345678", contact_type: "phone", label: "mobile", is_primary: true },
            ],
            note: "主业主",
          },
          relation_type: "primary_owner",
          source: "manual",
        },
      },
      {
        path: "/rooms/room-1/subjects",
        method: "POST",
        data: { subject_id: "subject-2", relation_type: "contact", source: "manual" },
      },
      {
        path: "/rooms/room-1/subjects/binding-1",
        method: "PATCH",
        data: { version: 1, relation_type: "co_owner" },
      },
      { path: "/subjects/subject-1?include_sensitive=true" },
      {
        path: "/subjects/subject-1",
        method: "PATCH",
        data: {
          version: 2,
          individual_name: "张晓敏",
          contacts: [
            { value: "+8613912345678", contact_type: "phone", label: "mobile", is_primary: true },
          ],
          note: null,
        },
      },
      {
        path: "/rooms/room-1/subjects/binding-1",
        method: "DELETE",
        data: { version: 2, reason: "关系登记有误" },
      },
    ]);
  });

  it("uses the formal room vehicle contracts", async () => {
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "vehicles-1" } });

    await listRoomVehicles("room-1");
    await listRoomVehicles("room-1", true);
    await bindRoomVehicle("room-1", {
      vehicle: {
        plate_number: "粤B12345",
        plate_color: "blue",
        vehicle_type: "small_car",
        brand: "比亚迪",
      },
      relation_type: "resident",
      source: "manual",
    });
    await bindRoomVehicle("room-1", {
      vehicle_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
      relation_type: "tenant",
      source: "manual",
    });
    await unbindRoomVehicle("room-1", "binding-1", {
      version: 2,
      reason: "车辆已迁出",
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/rooms/room-1/vehicles" },
      { path: "/rooms/room-1/vehicles?include_sensitive=true" },
      {
        path: "/rooms/room-1/vehicles",
        method: "POST",
        data: {
          vehicle: {
            plate_number: "粤B12345",
            plate_color: "blue",
            vehicle_type: "small_car",
            brand: "比亚迪",
          },
          relation_type: "resident",
          source: "manual",
        },
      },
      {
        path: "/rooms/room-1/vehicles",
        method: "POST",
        data: {
          vehicle_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
          relation_type: "tenant",
          source: "manual",
        },
      },
      {
        path: "/rooms/room-1/vehicles/binding-1",
        method: "DELETE",
        data: { version: 2, reason: "车辆已迁出" },
      },
    ]);
  });

  it("searches subjects and vehicles without putting sensitive values in URLs", async () => {
    vi.mocked(request).mockResolvedValue({
      data: { items: [], next_cursor: null, has_more: false },
      meta: { request_id: "search-1" },
    });

    await searchSubjects({ phone: "13800001234", cursor: "subject-next", page_size: 20 });
    await searchVehicles({ plate_number: "粤B12345", cursor: "vehicle-next", page_size: 20 });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      {
        path: "/subjects/actions/search",
        method: "POST",
        data: { phone: "13800001234", cursor: "subject-next", page_size: 20 },
      },
      {
        path: "/vehicles/actions/search",
        method: "POST",
        data: { plate_number: "粤B12345", cursor: "vehicle-next", page_size: 20 },
      },
    ]);
  });
});
