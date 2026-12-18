import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

import { describe, expect, it } from "vitest";
import sharp from "sharp";

import {
  resolveIconSource,
  type AppIconName,
  type AppIconTone,
} from "@/components/base/icon";

const sourceRoot = resolve(__dirname, "../src");

function vueFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return vueFiles(path);
    return entry.name.endsWith(".vue") ? [path] : [];
  });
}

function staticallyReferencedIcons(): string[] {
  const sources = new Set<string>();
  for (const file of vueFiles(sourceRoot)) {
    const source = readFileSync(file, "utf8");
    for (const match of source.matchAll(/<AppIcon\b[^>]*?\/?>/gs)) {
      const tag = match[0];
      const name = /(?:^|\s)name="([^"]+)"/.exec(tag)?.[1];
      if (!name) continue;
      const tone = /(?:^|\s)tone="([^"]+)"/.exec(tag)?.[1] ?? "navy";
      sources.add(
        resolveIconSource(name as AppIconName, tone as AppIconTone),
      );
    }
  }
  return [...sources];
}

const tabBarIcons = [
  "tab-buildings.png",
  "tab-buildings-selected.png",
  "tab-storefront.png",
  "tab-storefront-selected.png",
  "tab-car.png",
  "tab-car-selected.png",
  "tab-chart-bar.png",
  "tab-chart-bar-selected.png",
  "tab-user.png",
  "tab-user-selected.png",
] as const;

describe("AppIcon", () => {
  it("resolves generated cross-platform assets", () => {
    expect(resolveIconSource("users", "primary")).toBe(
      "/static/icons/users-primary.png",
    );
    expect(resolveIconSource("copy", "warning")).toBe(
      "/static/icons/copy-warning.png",
    );
  });

  it("ships the orange copy action icon", async () => {
    const image = await sharp("src/static/icons/copy-warning.png").metadata();
    expect(image.format).toBe("png");
    expect(image.width).toBe(96);
    expect(image.height).toBe(96);
  });

  it("ships every statically referenced icon asset", () => {
    for (const source of staticallyReferencedIcons()) {
      const file = resolve(__dirname, "..", "src", source.replace(/^\//, ""));
      expect(statSync(file).isFile(), `${source} 缺失，请运行 pnpm icons:generate`).toBe(true);
    }
  });

  it("keeps native tabBar icons as non-palette RGBA PNGs", async () => {
    const metadata = await Promise.all(
      tabBarIcons.map((icon) => sharp(`src/static/icons/${icon}`).metadata()),
    );

    for (const image of metadata) {
      expect(image.format).toBe("png");
      expect(image.width).toBe(81);
      expect(image.height).toBe(81);
      expect(image.channels).toBe(4);
      expect(image.hasAlpha).toBe(true);
      expect(image.isPalette).toBe(false);
    }
  });
});
