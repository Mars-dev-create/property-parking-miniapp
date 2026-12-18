import { describe, expect, it } from "vitest";

import { normalizeSelectedDocument } from "@/api/files";

describe("import file selection", () => {
  it("normalizes WeChat message file results", () => {
    expect(
      normalizeSelectedDocument({
        tempFiles: [
          {
            path: "wxfile://tmp/property.xlsx",
            name: "物业数据.xlsx",
            size: 2048,
          },
        ],
      }),
    ).toEqual({
      filePath: "wxfile://tmp/property.xlsx",
      fileName: "物业数据.xlsx",
      sizeBytes: 2048,
    });
  });

  it("normalizes H5 file results and falls back to the path name", () => {
    expect(
      normalizeSelectedDocument({
        tempFilePaths: ["blob:http://localhost/物业导入.xlsx"],
        tempFiles: [{ tempFilePath: "blob:http://localhost/物业导入.xlsx", size: 512 }],
      }),
    ).toEqual({
      filePath: "blob:http://localhost/物业导入.xlsx",
      fileName: "物业导入.xlsx",
      sizeBytes: 512,
    });
  });

  it("rejects empty selection results", () => {
    expect(() => normalizeSelectedDocument({ tempFiles: [] })).toThrow(
      "未读取到所选 Excel 文件",
    );
  });
});
