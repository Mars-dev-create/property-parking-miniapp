import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile } from "@/api/download";
import {
  forgetShopCover,
  loadShopCover,
  peekShopCover,
  rememberShopCover,
  resolveShopCoverFromFiles,
} from "@/pages/shop/shop-cover-cache";
import { listShopFiles, shopImageContentPath, type FileBindingData } from "@/services/shops";

vi.mock("@/api/download", () => ({ downloadFile: vi.fn() }));
vi.mock("@/services/shops", async () => {
  const actual = await vi.importActual<typeof import("@/services/shops")>("@/services/shops");
  return {
    ...actual,
    listShopFiles: vi.fn(),
  };
});

function binding(fileId: string): FileBindingData {
  return {
    binding_id: `b-${fileId}`,
    file: {
      file_id: fileId,
      original_name: "front.jpg",
      purpose: "shop_image",
      content_type: "image/jpeg",
      size_bytes: 1200,
      sha256: "a".repeat(64),
      scan_status: "clean",
      status: "active",
      expires_at: null,
      created_at: "2026-09-18T00:00:00Z",
      version: 1,
    },
    resource_type: "shop",
    resource_id: "shop-1",
    binding_type: "shop_image",
    sort_order: 0,
    status: "active",
    version: 1,
  };
}

describe("商铺列表封面缓存", () => {
  beforeEach(() => {
    forgetShopCover("shop-1");
    vi.mocked(downloadFile).mockReset();
    vi.mocked(listShopFiles).mockReset();
  });

  it("没有图片时清空封面", async () => {
    rememberShopCover("shop-1", "file-old", "/tmp/old.jpg");
    await expect(resolveShopCoverFromFiles("shop-1", [])).resolves.toBe("");
    expect(peekShopCover("shop-1")).toBe("");
    expect(downloadFile).not.toHaveBeenCalled();
  });

  it("同一文件不重复下载", async () => {
    vi.mocked(downloadFile).mockResolvedValue("/tmp/front.jpg");
    await expect(resolveShopCoverFromFiles("shop-1", [binding("file-1")])).resolves.toBe(
      "/tmp/front.jpg",
    );
    await expect(resolveShopCoverFromFiles("shop-1", [binding("file-1")])).resolves.toBe(
      "/tmp/front.jpg",
    );
    expect(downloadFile).toHaveBeenCalledTimes(1);
  });

  it("列表封面走 files 接口最后一张（最新门头图）", async () => {
    vi.mocked(listShopFiles).mockResolvedValue({
      resource_type: "shop",
      resource_id: "shop-1",
      items: [binding("file-1"), binding("file-2")],
      total: 2,
    });
    vi.mocked(downloadFile).mockResolvedValue("/tmp/cover.jpg");
    await expect(loadShopCover("shop-1")).resolves.toBe("/tmp/cover.jpg");
    expect(listShopFiles).toHaveBeenCalledWith("shop-1");
    expect(downloadFile).toHaveBeenCalledWith({
      path: shopImageContentPath("shop-1", "file-2"),
    });
  });
});
