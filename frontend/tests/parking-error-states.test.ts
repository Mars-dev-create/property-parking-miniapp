import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(relativePath: string): string {
  return readFileSync(resolve(root, relativePath), "utf8");
}

const pages = {
  detail: read("src/pages/parking-extra/detail/index.vue"),
  subjects: read("src/pages/parking-extra/subjects/index.vue"),
  operations: read("src/pages/parking-extra/operations/index.vue"),
};

describe("车位二级页缺少参数与加载失败", () => {
  it.each(Object.entries(pages))("%s 页展示可重试的错误态", (_name, source) => {
    expect(source).toContain('from "@/components/base/AppStatePanel.vue"');
    expect(source).toContain("loadError");
    expect(source).toContain("缺少车位编号");
    expect(source).toContain('action-label="重新加载"');
    expect(source).toContain('@action="load"');
  });

  it.each(Object.entries(pages))("%s 页不再只靠 toast 吞掉加载失败", (_name, source) => {
    expect(source).toContain("loadError.value = getAssetErrorMessage(error)");
  });
});
