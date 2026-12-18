import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const repoRoot = resolve(frontendRoot, "..");

function firstExisting(paths) {
  return paths.find((path) => path && existsSync(path)) ?? null;
}

function resolveCliPath() {
  if (process.env.WECHAT_DEVTOOLS_CLI?.trim()) {
    return process.env.WECHAT_DEVTOOLS_CLI.trim();
  }
  if (process.platform === "darwin") {
    return firstExisting([
      "/Applications/wechatwebdevtools.app/Contents/MacOS/cli",
      "/Applications/微信开发者工具.app/Contents/MacOS/cli",
    ]);
  }
  if (process.platform === "win32") {
    return firstExisting([
      "C:\\Program Files (x86)\\Tencent\\微信web开发者工具\\cli.bat",
      "C:\\Program Files\\Tencent\\微信web开发者工具\\cli.bat",
    ]);
  }
  return null;
}

function parseArgs(argv) {
  const args = {
    build: null,
    only: "",
    list: false,
    screenshots: true,
    allure: true,
    port: null,
    project: "",
  };
  for (const raw of argv) {
    if (raw === "--") continue;
    if (raw === "--build") args.build = true;
    else if (raw === "--no-build") args.build = false;
    else if (raw === "--list") args.list = true;
    else if (raw === "--no-allure") args.allure = false;
    else if (raw === "--no-screenshots") args.screenshots = false;
    else if (raw.startsWith("--only=")) args.only = raw.slice("--only=".length).trim();
    else if (raw.startsWith("--port=")) args.port = Number(raw.slice("--port=".length));
    else if (raw.startsWith("--project=")) args.project = raw.slice("--project=".length).trim();
    else {
      throw new Error(`未知参数：${raw}`);
    }
  }
  return args;
}

function readBuiltApiBaseUrl(projectPath) {
  const envFile = join(projectPath, "config", "env.js");
  if (!existsSync(envFile)) return "";
  const content = readFileSync(envFile, "utf8");
  const match = content.match(/apiBaseUrl:[\s\S]{0,160}?"(https:\/\/[^"]+)"/);
  if (match) return match[1];
  const fallback = content.match(/https:\/\/[^"']+/);
  return fallback ? fallback[0] : "";
}

function compactTimestamp(date = new Date()) {
  return date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}Z$/, "Z");
}

export function loadConfig(argv = process.argv.slice(2)) {
  const args = parseArgs(argv);
  const projectPath = resolve(
    process.env.MP_UI_PROJECT_PATH?.trim() ||
      args.project ||
      join(frontendRoot, "dist", "build", "mp-weixin"),
  );
  const builtApiBaseUrl = readBuiltApiBaseUrl(projectPath);
  const apiBaseUrl = (
    process.env.MP_UI_API_BASE_URL?.trim() ||
    process.env.VITE_API_BASE_URL?.trim() ||
    builtApiBaseUrl ||
    "https://api.youmide.cloud/api/v1"
  ).replace(/\/+$/, "");

  const runId = process.env.MP_UI_RUN_ID?.trim() || `${compactTimestamp()}-mp-ui`;
  const evidenceDir = resolve(
    process.env.MP_UI_EVIDENCE_DIR?.trim() ||
      join(repoRoot, "harness", "evidence", "runs", runId),
  );

  const automationPort = Number(
    args.port || process.env.MP_UI_PORT || 9420,
  );
  if (!Number.isInteger(automationPort) || automationPort < 1 || automationPort > 65535) {
    throw new Error("MP_UI_PORT/--port 必须是 1-65535 的整数");
  }

  return {
    args,
    runId,
    frontendRoot,
    repoRoot,
    projectPath,
    apiBaseUrl,
    builtApiBaseUrl,
    cliPath: resolveCliPath(),
    wsEndpoint: process.env.MP_UI_WS_ENDPOINT?.trim() || "",
    automationPort,
    launchTimeoutMs: Number(process.env.MP_UI_LAUNCH_TIMEOUT_MS || 90_000),
    specTimeoutMs: Number(process.env.MP_UI_SPEC_TIMEOUT_MS || 90_000),
    routeSettleMs: Number(process.env.MP_UI_ROUTE_SETTLE_MS || 1_200),
    screenshots: args.screenshots && process.env.MP_UI_SCREENSHOTS !== "0",
    build: args.build === true || (args.build === null && !existsSync(join(projectPath, "app.json"))),
    only: args.only || process.env.MP_UI_ONLY?.trim() || "",
    list: args.list,
    writeEnabled: process.env.MP_UI_WRITE === "1",
    allureEnabled: args.allure && process.env.MP_UI_ALLURE !== "0",
    allureResultsDir:
      process.env.MP_UI_ALLURE_RESULTS_DIR?.trim() ||
      join(evidenceDir, "allure-results"),
    allureReportDir:
      process.env.MP_UI_ALLURE_REPORT_DIR?.trim() ||
      join(evidenceDir, "allure-report"),
    writePrefix:
      process.env.MP_UI_WRITE_PREFIX?.trim() || "自动化测试",
    testRoomId: process.env.MP_UI_TEST_ROOM_ID?.trim() || "",
    evidenceDir,
    sessionStorageKey: "property-auth-refresh-v1",
  };
}

export function publicConfig(config) {
  return {
    runId: config.runId,
    projectPath: config.projectPath,
    apiBaseUrl: config.apiBaseUrl,
    cliPath: config.cliPath,
    wsEndpoint: config.wsEndpoint || null,
    automationPort: config.automationPort,
    evidenceDir: config.evidenceDir,
    build: config.build,
    only: config.only || null,
    writeEnabled: config.writeEnabled,
    testRoomConfigured: Boolean(config.testRoomId),
    allure: config.allureEnabled,
  };
}
