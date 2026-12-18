import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile, openCsvDocument, openXlsxDocument } from "@/api/download";

vi.mock("@/config/env", () => ({ requireApiBaseUrl: () => "http://api.test" }));
vi.mock("@/api/context", () => ({
  getApiRequestContext: () => ({
    accessToken: "access-token",
    tenantId: "tenant-1",
    communityId: "community-1",
  }),
}));
vi.mock("@/api/session-refresh", () => ({ refreshSessionOnce: vi.fn() }));

describe("authenticated file download", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("injects auth and scope headers into downloads", async () => {
    const downloadFileMock = vi.fn((options: UniApp.DownloadFileOption) => {
      options.success?.({
        statusCode: 200,
        tempFilePath: "/tmp/template.xlsx",
        errMsg: "downloadFile:ok",
      });
      return {} as UniApp.DownloadTask;
    });
    vi.stubGlobal("uni", { downloadFile: downloadFileMock });

    await expect(
      downloadFile({
        path: "/imports/template",
        header: { "X-Export-Download-Token": "one-time-token" },
      }),
    ).resolves.toBe(
      "/tmp/template.xlsx",
    );
    expect(downloadFileMock).toHaveBeenCalledWith(
      expect.objectContaining({
        url: "http://api.test/imports/template",
        header: expect.objectContaining({
          Authorization: "Bearer access-token",
          "X-Tenant-ID": "tenant-1",
          "X-Community-ID": "community-1",
          "X-Export-Download-Token": "one-time-token",
        }),
      }),
    );
  });

  it("opens downloaded workbooks with the platform document viewer", async () => {
    const openDocument = vi.fn((options: UniApp.OpenDocumentOptions) => {
      options.success?.({ errMsg: "openDocument:ok" });
    });
    vi.stubGlobal("uni", { openDocument });

    await expect(openXlsxDocument("/tmp/errors.xlsx")).resolves.toBeUndefined();
    expect(openDocument).toHaveBeenCalledWith(
      expect.objectContaining({
        filePath: "/tmp/errors.xlsx",
        fileType: "xlsx",
        showMenu: true,
      }),
    );
  });

  it("opens CSV exports with the platform document viewer", async () => {
    const openDocument = vi.fn((options: UniApp.OpenDocumentOptions) => {
      options.success?.({ errMsg: "openDocument:ok" });
    });
    vi.stubGlobal("uni", { openDocument });

    await expect(openCsvDocument("/tmp/export.csv")).resolves.toBeUndefined();
    expect(openDocument).toHaveBeenCalledWith(
      expect.objectContaining({
        filePath: "/tmp/export.csv",
        fileType: "csv",
        showMenu: true,
      }),
    );
  });
});
