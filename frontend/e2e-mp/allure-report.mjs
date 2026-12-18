#!/usr/bin/env node
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

import { repoRoot } from "./config.mjs";
import { buildAllureReport, latestSummaryPath } from "./allure.mjs";

function parseArgs(argv) {
  const args = { summary: "", report: "" };
  for (const raw of argv) {
    if (raw === "--") continue;
    if (raw.startsWith("--summary=")) args.summary = raw.slice("--summary=".length).trim();
    else if (raw.startsWith("--report=")) args.report = raw.slice("--report=".length).trim();
    else {
      throw new Error(`未知参数：${raw}`);
    }
  }
  return args;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const summaryPath = args.summary
    ? resolve(args.summary)
    : latestSummaryPath(repoRoot);
  if (!summaryPath || !existsSync(summaryPath)) {
    throw new Error("找不到 summary.json，请用 --summary= 指定");
  }
  const report = JSON.parse(readFileSync(summaryPath, "utf8"));
  const evidenceDir = dirname(summaryPath);
  const config = {
    evidenceDir,
    allureEnabled: true,
    allureResultsDir: join(evidenceDir, "allure-results"),
    allureReportDir: args.report
      ? resolve(args.report)
      : join(evidenceDir, "allure-report"),
    apiBaseUrl: report.config?.apiBaseUrl ?? "-",
    projectPath: report.config?.projectPath ?? "-",
    automationPort: report.config?.automationPort ?? "-",
    wsEndpoint: report.config?.wsEndpoint ?? "",
  };
  const info = buildAllureReport(report, config, console);
  if (!info.generated) {
    throw new Error(`Allure 报告生成失败：${info.reason ?? "未知原因"}`);
  }
  console.log(`Allure 结果：${info.resultsDir}`);
  console.log(`Allure 报告：${info.reportIndex}`);
  console.log(
    `打开方式：python3 -m http.server 4180 --directory ${info.reportDir} 后访问 http://127.0.0.1:4180/`,
  );
  console.log(`或：allure open ${info.reportDir}`);
}

try {
  main();
} catch (error) {
  console.error(String(error?.stack ?? error));
  process.exitCode = 1;
}
