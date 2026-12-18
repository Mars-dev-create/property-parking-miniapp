import { downloadFile } from "@/api/download";
import {
  listShopFiles,
  shopImageContentPath,
  type FileBindingData,
} from "@/services/shops";

const coverByShop = new Map<string, { fileId: string; path: string }>();
const inflight = new Map<string, Promise<string>>();

export function peekShopCover(shopId: string): string {
  return coverByShop.get(shopId)?.path ?? "";
}

export function rememberShopCover(shopId: string, fileId: string, path: string): void {
  coverByShop.set(shopId, { fileId, path });
}

export function forgetShopCover(shopId: string): void {
  coverByShop.delete(shopId);
}

export async function resolveShopCoverFromFiles(
  shopId: string,
  files: readonly FileBindingData[],
): Promise<string> {
  const cover = files[files.length - 1];
  if (!cover) {
    forgetShopCover(shopId);
    return "";
  }
  const cached = coverByShop.get(shopId);
  if (cached?.fileId === cover.file.file_id) return cached.path;
  const path = await downloadFile({
    path: shopImageContentPath(shopId, cover.file.file_id),
  });
  rememberShopCover(shopId, cover.file.file_id, path);
  return path;
}

export async function loadShopCover(shopId: string): Promise<string> {
  const pending = inflight.get(shopId);
  if (pending) return pending;
  const task = (async () => {
    try {
      const files = await listShopFiles(shopId);
      return await resolveShopCoverFromFiles(shopId, files.items);
    } catch {
      return peekShopCover(shopId);
    } finally {
      inflight.delete(shopId);
    }
  })();
  inflight.set(shopId, task);
  return task;
}
