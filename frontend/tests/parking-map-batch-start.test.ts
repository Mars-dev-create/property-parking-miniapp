import { describe, expect, it } from "vitest";

import {
  parkingMapBatchStartLabel,
  resolveParkingMapPoint,
} from "@/pages/parking-extra/map-editor/batch-start";

describe("parking map batch start", () => {
  it("accepts a map point directly", () => {
    expect(resolveParkingMapPoint({ x: 12.34, y: 5 })).toEqual({ x: 12.34, y: 5 });
  });

  it("unwraps uni-app custom event payloads", () => {
    expect(resolveParkingMapPoint({ detail: { x: 1, y: 2 } })).toEqual({ x: 1, y: 2 });
    expect(resolveParkingMapPoint({ detail: [{ x: 3, y: 4 }] })).toEqual({ x: 3, y: 4 });
  });

  it("ignores native tap wrappers without a finite point", () => {
    expect(resolveParkingMapPoint({ type: "tap", target: {}, detail: { x: "12", y: "8" } })).toBeUndefined();
    expect(resolveParkingMapPoint({ type: "tap", detail: {} })).toBeUndefined();
    expect(resolveParkingMapPoint(undefined)).toBeUndefined();
  });

  it("formats a start label only for real points", () => {
    expect(parkingMapBatchStartLabel(undefined)).toBe("先点击画布确定起点");
    expect(parkingMapBatchStartLabel({ x: 12.34, y: 5 })).toBe("起点 (12.3, 5.0)");
  });
});
