import { describe, expect, it } from "vitest";

import { normalizeApiBaseUrl, parseStrictBoolean } from "../src/config/env";

describe("normalizeApiBaseUrl", () => {
  it("removes surrounding whitespace and trailing slashes", () => {
    expect(normalizeApiBaseUrl("  https://api.example.test///  ")).toBe(
      "https://api.example.test",
    );
  });

  it("keeps an unset URL empty so requests fail explicitly", () => {
    expect(normalizeApiBaseUrl(undefined)).toBe("");
  });
});

describe("parseStrictBoolean", () => {
  it("only enables an explicitly true flag", () => {
    expect(parseStrictBoolean("true")).toBe(true);
    expect(parseStrictBoolean(" TRUE ")).toBe(true);
    expect(parseStrictBoolean("1")).toBe(false);
    expect(parseStrictBoolean("yes")).toBe(false);
    expect(parseStrictBoolean(undefined)).toBe(false);
  });
});
