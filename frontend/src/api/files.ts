export type SelectedImage = {
  filePath: string;
  fileName: string;
  sizeBytes: number;
};

export type SelectedDocument = {
  filePath: string;
  fileName: string;
  sizeBytes: number;
};

type FileChooserOptions = {
  count: number;
  type: "all" | "file";
  extension: string[];
  success(result: unknown): void;
  fail(error: unknown): void;
};

type FileChooser = (options: FileChooserOptions) => void;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function errorMessage(error: unknown): string {
  if (!isRecord(error)) return "";
  return typeof error.errMsg === "string" ? error.errMsg : "";
}

export function normalizeSelectedDocument(result: unknown): SelectedDocument {
  if (!isRecord(result)) {
    throw new Error("未读取到所选 Excel 文件");
  }
  const files = Array.isArray(result.tempFiles) ? result.tempFiles : [];
  const firstFile = isRecord(files[0]) ? files[0] : null;
  const filePaths = Array.isArray(result.tempFilePaths) ? result.tempFilePaths : [];
  const firstPath = typeof filePaths[0] === "string" ? filePaths[0] : "";
  const filePath =
    (firstFile && typeof firstFile.path === "string" ? firstFile.path : "") ||
    (firstFile && typeof firstFile.tempFilePath === "string"
      ? firstFile.tempFilePath
      : "") ||
    firstPath;
  if (!filePath) {
    throw new Error("未读取到所选 Excel 文件");
  }
  const pathName = filePath.split("?")[0]?.split("/").pop() || "物业基础数据.xlsx";
  const fileName =
    firstFile && typeof firstFile.name === "string" && firstFile.name.trim()
      ? firstFile.name.trim()
      : pathName;
  const sizeBytes =
    firstFile && typeof firstFile.size === "number" && Number.isFinite(firstFile.size)
      ? firstFile.size
      : 0;
  return { filePath, fileName, sizeBytes };
}

export function chooseSingleImportWorkbook(): Promise<SelectedDocument | null> {
  return new Promise((resolve, reject) => {
    const wxApi = (globalThis as { wx?: { chooseMessageFile?: FileChooser } }).wx;
    const uniApi = uni as unknown as { chooseFile?: FileChooser };
    const chooser = wxApi?.chooseMessageFile ?? uniApi.chooseFile;
    if (!chooser) {
      reject(new Error("当前平台不支持选择 Excel 文件"));
      return;
    }
    chooser({
      count: 1,
      type: wxApi?.chooseMessageFile ? "file" : "all",
      extension: ["xlsx"],
      success(result) {
        try {
          resolve(normalizeSelectedDocument(result));
        } catch (error) {
          reject(error);
        }
      },
      fail(error) {
        const message = errorMessage(error);
        if (message.includes("cancel")) {
          resolve(null);
          return;
        }
        reject(new Error(message || "选择 Excel 文件失败"));
      },
    });
  });
}

export function chooseSingleAssetDocument(): Promise<SelectedDocument | null> {
  return new Promise((resolve, reject) => {
    const wxApi = (globalThis as { wx?: { chooseMessageFile?: FileChooser } }).wx;
    const uniApi = uni as unknown as { chooseFile?: FileChooser };
    const chooser = wxApi?.chooseMessageFile ?? uniApi.chooseFile;
    if (!chooser) {
      reject(new Error("当前平台不支持选择附件"));
      return;
    }
    chooser({
      count: 1,
      type: wxApi?.chooseMessageFile ? "file" : "all",
      extension: ["jpg", "jpeg", "png", "pdf"],
      success(result) {
        try {
          resolve(normalizeSelectedDocument(result));
        } catch {
          reject(new Error("未读取到所选附件"));
        }
      },
      fail(error) {
        const message = errorMessage(error);
        if (message.includes("cancel")) {
          resolve(null);
          return;
        }
        reject(new Error(message || "选择附件失败"));
      },
    });
  });
}

export function chooseSingleImage(
  emptyMessage = "未读取到所选图片",
  failureMessage = "选择图片失败",
): Promise<SelectedImage | null> {
  return new Promise((resolve, reject) => {
    uni.chooseImage({
      count: 1,
      sizeType: ["compressed"],
      sourceType: ["album", "camera"],
      extension: ["jpg", "jpeg", "png"],
      success(result) {
        const filePaths = Array.isArray(result.tempFilePaths)
          ? result.tempFilePaths
          : [result.tempFilePaths];
        const files = Array.isArray(result.tempFiles) ? result.tempFiles : [result.tempFiles];
        const filePath = filePaths[0];
        const firstFile = files[0];
        if (!filePath) {
          reject(new Error(emptyMessage));
          return;
        }
        const pathName = filePath.split("?")[0]?.split("/").pop() || "所选图片";
        const fileName =
          firstFile && "name" in firstFile && typeof firstFile.name === "string"
            ? firstFile.name
            : pathName;
        const reportedSize = firstFile && "size" in firstFile ? firstFile.size : 0;
        if (typeof reportedSize === "number" && reportedSize > 0) {
          resolve({ filePath, fileName, sizeBytes: reportedSize });
          return;
        }
        uni.getFileInfo({
          filePath,
          success(info) {
            resolve({ filePath, fileName, sizeBytes: info.size });
          },
          fail() {
            resolve({ filePath, fileName, sizeBytes: 0 });
          },
        });
      },
      fail(error) {
        const message = typeof error?.errMsg === "string" ? error.errMsg : "";
        if (message.includes("cancel")) {
          resolve(null);
          return;
        }
        reject(new Error(message || failureMessage));
      },
    });
  });
}
