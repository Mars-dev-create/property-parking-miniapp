import { describe, expect, it } from "vitest";

import {
  buildParkingLedgerCreateUrl,
  buildParkingSubjectRegistrationUrl,
} from "@/pages/parking/layout/navigation";

describe("parking layout registration navigation", () => {
  it("builds an independent subject page route", () => {
    expect(buildParkingSubjectRegistrationUrl("space / 001")).toBe(
      "/pages/parking-extra/subjects/index?id=space%20%2F%20001",
    );
  });

  it("opens the existing create-ledger page without an id", () => {
    expect(buildParkingLedgerCreateUrl()).toBe("/pages/parking-extra/ledger-form/index");
  });
});
