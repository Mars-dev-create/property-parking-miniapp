import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const source = readFileSync(
  resolve(root, "src/pages/profile/notifications/index.vue"),
  "utf8",
);

describe("notification page layout", () => {
  it("keeps the navigation title as the only page title", () => {
    expect(source).not.toContain("notifications-header__title");
    expect(source).not.toContain("notifications-header");
  });

  it("keeps bulk read as a list action below the filters", () => {
    expect(source).toContain("notifications-actions");
    expect(source).toContain("notifications-read-all");
    expect(source).toContain("全部已读");
  });
});
