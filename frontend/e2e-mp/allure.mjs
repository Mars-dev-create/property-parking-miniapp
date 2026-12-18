import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { join } from "node:path";

import { frontendRoot } from "./config.mjs";

const FEATURE_RULES = [
  {
    feature: "基础链路",
    ids: ["shell", "tabs", "subpackages", "deep-links", "missing-params"],
  },
  { feature: "商铺", ids: ["shop-detail", "shop-create-form", "shop-fee", "shop-utility", "shop-filter", "refresh"] },
  { feature: "车位", ids: ["parking-overview", "parking-detail", "garage-write"] },
  { feature: "统计", ids: ["statistics-home", "statistics-modules", "statistics-scope"] },
  { feature: "我的", ids: ["profile-home", "profile-pages", "profile-groups-join", "invite-code", "member-filter", "permissions-vip"] },
  {
    feature: "楼栋与住户",
    ids: [
      "building-form",
      "owner-form",
      "tenant-form",
      "resident-form",
      "building-write",
      "room-people-write",
    ],
  },
  { feature: "费用与表单", ids: ["form-validation", "room-fee"] },
];

const WRITE_SPECS = new Set([
  "garage-write",
  "building-write",
  "room-people-write",
]);

function featureFor(specId) {
  const match = FEATURE_RULES.find((rule) => rule.ids.includes(specId));
  return match?.feature ?? "其他";
}

function statusFor(spec) {
  if (spec.status === "passed") return "passed";
  if (spec.status === "skipped") return "skipped";
  return "failed";
}

function statusDetails(spec) {
  if (spec.status === "failed") {
    const error = String(spec.error ?? "用例失败");
    return {
      message: error.split("\n")[0].slice(0, 500),
      trace: error,
      known: false,
      muted: false,
      flaky: false,
    };
  }
  if (spec.status === "skipped") {
    return {
      message: spec.notes?.[0] ?? "用例跳过",
      trace: "",
      known: false,
      muted: false,
      flaky: false,
    };
  }
  return {
    message: "",
    trace: "",
    known: false,
    muted: false,
    flaky: false,
  };
}

function labelsFor(spec) {
  return [
    { name: "epic", value: "物业管理小程序" },
    { name: "feature", value: featureFor(spec.id) },
    { name: "story", value: spec.title },
    { name: "suite", value: "微信小程序 UI 自动化" },
    { name: "package", value: `mp-ui.${featureFor(spec.id)}` },
    { name: "severity", value: WRITE_SPECS.has(spec.id) ? "critical" : "normal" },
    { name: "tag", value: WRITE_SPECS.has(spec.id) ? "controlled-write" : "read-only" },
  ];
}

function attachmentFor(config, resultsDir, relativePath) {
  const source = join(config.evidenceDir, relativePath);
  if (!existsSync(source)) return null;
  const extension = relativePath.toLowerCase().endsWith(".png") ? ".png" : "";
  const fileName = `${randomUUID()}-attachment${extension}`;
  copyFileSync(source, join(resultsDir, fileName));
  return {
    name: relativePath.split("/").pop() ?? "screenshot",
    source: fileName,
    type: "image/png",
  };
}

function propertiesText(report, config) {
  const lines = [
    `Run.ID=${report.runId}`,
    `API.Base=${config.apiBaseUrl}`,
    `Project.Path=${config.projectPath}`,
    `Automation.Port=${config.wsEndpoint ?? config.automationPort}`,
    `Session.Mode=${report.session?.mode ?? "-"}`,
    `Session.Scope=${report.session?.hasScope ? "已绑定" : "未绑定"}`,
  ];
  return `${lines.join("\n")}\n`;
}

function writeStaticFiles(report, config, resultsDir) {
  writeFileSync(
    join(resultsDir, "environment.properties"),
    propertiesText(report, config),
    "utf8",
  );
  writeFileSync(
    join(resultsDir, "executor.json"),
    `${JSON.stringify(
      {
        name: "mp-ui",
        type: "local",
        buildName: report.runId,
        buildUrl: "",
        reportName: "微信小程序 UI 自动化",
      },
      null,
      2,
    )}\n`,
    "utf8",
  );
  writeFileSync(
    join(resultsDir, "categories.json"),
    `${JSON.stringify(
      [
        { name: "产品缺陷", matchedStatuses: ["failed"] },
        { name: "环境阻塞", matchedStatuses: ["broken"] },
      ],
      null,
      2,
    )}\n`,
    "utf8",
  );
}

export function writeAllureResults(report, config) {
  const resultsDir =
    config.allureResultsDir ?? join(config.evidenceDir, "allure-results");
  rmSync(resultsDir, { recursive: true, force: true });
  mkdirSync(resultsDir, { recursive: true });

  writeStaticFiles(report, config, resultsDir);

  const baseStart = Date.parse(report.startedAt) || Date.now();
  let cursor = baseStart;
  let attachments = 0;

  for (const spec of report.specs ?? []) {
    const start = Number.isFinite(spec.startedAt) ? spec.startedAt : cursor;
    const stop = Number.isFinite(spec.finishedAt)
      ? spec.finishedAt
      : start + (spec.durationMs ?? 0);
    cursor = stop;

    const screenshots = (spec.screenshots ?? [])
      .map((relativePath) => attachmentFor(config, resultsDir, relativePath))
      .filter(Boolean);
    attachments += screenshots.length;

    const steps = [
      {
        name: "执行用例",
        status: statusFor(spec),
        statusDetails: statusDetails(spec),
        stage: "finished",
        start,
        stop,
        steps: [],
        attachments: [],
        parameters: [],
      },
    ];
    if (screenshots.length) {
      steps.push({
        name: "证据截图",
        status: "passed",
        statusDetails: statusDetails({ status: "passed" }),
        stage: "finished",
        start: start + 1,
        stop: Math.max(start + 2, stop - 1),
        steps: [],
        attachments: screenshots,
        parameters: [],
      });
    }

    const payload = {
      uuid: randomUUID(),
      historyId: spec.id,
      testCaseId: spec.id,
      fullName: `mp-ui.${spec.id}`,
      name: spec.title,
      description: (spec.notes ?? []).join("\n"),
      status: statusFor(spec),
      statusDetails: statusDetails(spec),
      stage: "finished",
      start,
      stop,
      labels: labelsFor(spec),
      parameters: [{ name: "runId", value: report.runId }],
      links: [],
      steps,
      attachments: [],
    };
    writeFileSync(
      join(resultsDir, `${payload.uuid}-result.json`),
      `${JSON.stringify(payload, null, 2)}\n`,
      "utf8",
    );
  }

  return {
    resultsDir,
    tests: (report.specs ?? []).length,
    attachments,
  };
}

function resolveAllureBin() {
  const names =
    process.platform === "win32" ? ["allure.cmd", "allure"] : ["allure"];
  for (const name of names) {
    const path = join(frontendRoot, "node_modules", ".bin", name);
    if (existsSync(path)) return path;
  }
  return null;
}

export function generateAllureReport(config, logger = console) {
  const resultsDir =
    config.allureResultsDir ?? join(config.evidenceDir, "allure-results");
  const reportDir =
    config.allureReportDir ?? join(config.evidenceDir, "allure-report");
  if (!existsSync(resultsDir)) {
    return { generated: false, resultsDir, reportDir, reason: "没有 allure-results" };
  }
  const bin = resolveAllureBin();
  if (!bin) {
    return {
      generated: false,
      resultsDir,
      reportDir,
      reason: "未安装 allure-commandline，只生成了 allure-results",
    };
  }

  logger.log(`生成 Allure HTML 报告：${reportDir}`);
  const result = spawnSync(
    bin,
    ["generate", resultsDir, "-o", reportDir, "--clean"],
    {
      cwd: frontendRoot,
      env: process.env,
      encoding: "utf8",
      maxBuffer: 20 * 1024 * 1024,
    },
  );
  if (result.error || result.status !== 0) {
    return {
      generated: false,
      resultsDir,
      reportDir,
      reason: String(
        result.error?.message ??
          result.stderr?.trim().slice(-800) ??
          `allure 退出码 ${result.status}`,
      ),
    };
  }
  return {
    generated: existsSync(join(reportDir, "index.html")),
    resultsDir,
    reportDir,
  };
}

export function buildAllureReport(report, config, logger = console) {
  if (config.allureEnabled === false) {
    return { enabled: false };
  }
  const results = writeAllureResults(report, config);
  const generated = generateAllureReport(config, logger);
  return {
    enabled: true,
    ...results,
    ...generated,
    reportIndex: generated.generated
      ? join(generated.reportDir, "index.html")
      : null,
  };
}

export function latestSummaryPath(repoRoot) {
  const runsDir = join(repoRoot, "harness", "evidence", "runs");
  if (!existsSync(runsDir)) return null;
  const candidates = [];
  for (const name of readdirSync(runsDir)) {
    const summary = join(runsDir, name, "summary.json");
    if (existsSync(summary)) {
      candidates.push({ summary, mtime: statSync(summary).mtimeMs });
    }
  }
  candidates.sort((a, b) => b.mtime - a.mtime);
  return candidates[0]?.summary ?? null;
}
