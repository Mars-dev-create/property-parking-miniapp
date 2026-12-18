import { describe, expect, it } from "vitest";

import {
  emptyExplicitParkingSpace,
  emptyParkingOverride,
  emptyParkingPreviewDraft,
  parkingDraftFromGeneration,
  parkingSegmentSummary,
  validateParkingPreviewDraft,
} from "@/pages/parking/model";

describe("parking preview model", () => {
  it("summarizes a batch segment with its exact generated range", () => {
    const draft = emptyParkingPreviewDraft();
    draft.segments[0]!.floorLabel = " B2 ";
    draft.segments[0]!.zoneName = " C区 ";
    draft.segments[0]!.count = "12";
    draft.segments[0]!.numberPrefix = " c- ";
    draft.segments[0]!.startNumber = "21";
    draft.segments[0]!.numberWidth = "3";

    expect(parkingSegmentSummary(draft.segments[0]!)).toBe(
      "B2 · C区 · C-021–C-032 · 12 位",
    );
  });

  it("builds normalized rules input with optional advanced override", () => {
    const draft = emptyParkingPreviewDraft();
    draft.ledgerName = " 地下  车库一期 ";
    draft.segments[0]!.floorLabel = " B1 ";
    draft.segments[0]!.zoneName = " A区 ";
    draft.segments[0]!.count = "2";
    draft.segments[0]!.numberPrefix = " a- ";
    const override = emptyParkingOverride();
    override.spaceType = "mechanical";
    override.mechanicalLevel = "upper";
    override.chargingEnabled = true;
    draft.overrides.push(override);

    expect(validateParkingPreviewDraft(draft)).toEqual({
      ok: true,
      value: {
        ledger_name: "地下 车库一期",
        generation_mode: "rules",
        rules: {
          defaults: {
            space_type: "normal",
            charging_enabled: false,
            mechanical_level: null,
          },
          segments: [
            {
              floor_label: "B1",
              zone_name: "A区",
              count: 2,
              number_prefix: "A-",
              start_number: 1,
              number_width: 3,
            },
          ],
          floor_overrides: [],
          zone_overrides: [],
          intersection_overrides: [
            {
              floor_label: "B1",
              zone_name: "A区",
              space_type: "mechanical",
              charging_enabled: true,
              mechanical_level: "upper",
            },
          ],
        },
      },
    });
  });

  it("builds explicit facts and rejects invalid parent semantics", () => {
    const draft = emptyParkingPreviewDraft();
    draft.generationMode = "explicit";
    const first = emptyExplicitParkingSpace(1);
    first.spaceNo = " m-001 ";
    first.spaceType = "mechanical";
    first.mechanicalLevel = "upper";
    first.parentSpaceNo = "M-002";
    draft.explicitSpaces = [first];

    expect(validateParkingPreviewDraft(draft)).toMatchObject({
      ok: true,
      value: {
        generation_mode: "explicit",
        explicit_spaces: [
          {
            space_no: "M-001",
            mechanical_level: "upper",
            parent_space_no: "M-002",
          },
        ],
      },
    });

    first.spaceType = "normal";
    expect(validateParkingPreviewDraft(draft)).toEqual({
      ok: false,
      field: "space-0-parent",
      message: "只有子母或机械车位可以设置父车位",
    });
  });

  it("rejects invalid boundaries before calling the API", () => {
    const draft = emptyParkingPreviewDraft();
    draft.segments[0]!.count = "1001";
    expect(validateParkingPreviewDraft(draft)).toEqual({
      ok: false,
      field: "segment-0-count",
      message: "数量需为 1–1000",
    });
  });

  it("restores a rules generation detail into an editable local draft", () => {
    const draft = parkingDraftFromGeneration({
      ledger_name: "地下车库一期",
      generation_mode: "rules",
      rules: {
        defaults: {
          space_type: "normal",
          charging_enabled: false,
          mechanical_level: null,
        },
        segments: [
          {
            floor_label: "B2",
            zone_name: "C区",
            count: 2,
            number_prefix: "C-",
            start_number: 21,
            number_width: 3,
          },
        ],
        floor_overrides: [
          {
            floor_label: "B2",
            space_type: "mechanical",
            mechanical_level: "lower",
          },
        ],
        zone_overrides: [],
        intersection_overrides: [],
      },
    });

    expect(draft).toMatchObject({
      ledgerName: "地下车库一期",
      generationMode: "rules",
      segments: [
        {
          floorLabel: "B2",
          zoneName: "C区",
          count: "2",
          numberPrefix: "C-",
          startNumber: "21",
        },
      ],
      overrides: [
        {
          scope: "floor",
          floorLabel: "B2",
          spaceType: "mechanical",
          mechanicalLevel: "lower",
        },
      ],
    });
  });
});
