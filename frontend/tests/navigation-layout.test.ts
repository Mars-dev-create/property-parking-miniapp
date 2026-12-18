import { describe, expect, it } from "vitest";

import { resolveNativeNavigationStyle } from "../src/services/navigation-layout";

describe("native navigation layout", () => {
  it("uses the capsule rect when height and top are valid", () => {
    expect(
      resolveNativeNavigationStyle({ height: 32, top: 48 }, { statusBarHeight: 44 }),
    ).toEqual({
      "--native-navigation-height": "32px",
      "--native-navigation-top": "48px",
    });
  });

  it("falls back to status bar height when the capsule is missing", () => {
    expect(resolveNativeNavigationStyle(null, { statusBarHeight: 44 })).toEqual({
      "--native-navigation-height": "32px",
      "--native-navigation-top": "44px",
    });
  });

  it("ignores a zero-height capsule and uses window metrics", () => {
    expect(
      resolveNativeNavigationStyle({ height: 0, top: 48 }, { statusBarHeight: 20 }),
    ).toEqual({
      "--native-navigation-height": "32px",
      "--native-navigation-top": "20px",
    });
  });

  it("uses zero top when window metrics are also unavailable", () => {
    expect(resolveNativeNavigationStyle(null, {})).toEqual({
      "--native-navigation-height": "32px",
      "--native-navigation-top": "0px",
    });
  });
});
