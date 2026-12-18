#!/usr/bin/env node
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";

import { loadConfig } from "./config.mjs";
import {
  attachDiagnostics,
  assertMiniProgramIdentity,
  assert,
  byClass,
  byState,
  byTestId,
  currentPage,
  ensureSession,
  evidenceRelativePath,
  loadSampleData,
  openMiniProgram,
  pagePathIs,
  reLaunch,
  screenshot,
  sleep,
  switchTab,
  waitFor,
  waitForPage,
  waitForSettled,
} from "./helpers.mjs";
import { createReport, summarizeSpec, writeReport } from "./report.mjs";
import { buildAllureReport } from "./allure.mjs";

const SPEC_DIR = new URL("./specs/", import.meta.url);

class SpecSkip extends Error {
  constructor(reason) {
    super(reason);
    this.name = "SpecSkip";
  }
}

function log(message = "") {
  process.stdout.write(`${message}\n`);
}

function buildMiniProgram(config) {
  log(`重新构建微信小程序：pnpm build:mp-weixin`);
  const command = process.platform === "win32" ? "pnpm.cmd" : "pnpm";
  const result = spawnSync(command, ["build:mp-weixin"], {
    cwd: config.frontendRoot,
    env: process.env,
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`小程序构建失败，退出码 ${result.status ?? "unknown"}`);
  }
}

function assertProject(config) {
  const appJsonPath = join(config.projectPath, "app.json");
  if (!existsSync(appJsonPath)) {
    throw new Error(
      `找不到小程序构建产物：${appJsonPath}\n先运行 pnpm build:mp-weixin 或加 --build。`,
    );
  }
  const projectConfigPath = join(config.projectPath, "project.config.json");
  if (!existsSync(projectConfigPath)) {
    throw new Error(
      `构建产物缺少 project.config.json：${projectConfigPath}\n请重新构建后再运行。`,
    );
  }
}

async function discoverSpecs(config) {
  const names = readdirSync(SPEC_DIR)
    .filter((name) => name.endsWith(".spec.mjs"))
    .sort();
  const specs = [];
  for (const name of names) {
    const module = await import(
      pathToFileURL(join(fileURLToPath(SPEC_DIR), name)).href
    );
    const spec = module.default;
    if (!spec?.id || !spec?.title || typeof spec.run !== "function") {
      throw new Error(`spec 格式错误：${name} 需要导出 { id, title, run }`);
    }
    if (config.only && !`${spec.id} ${spec.title}`.includes(config.only)) {
      continue;
    }
    specs.push(spec);
  }
  return specs;
}

function withTimeout(work, timeoutMs, label) {
  let timer = null;
  const timeoutError = new Error(`${label} 超时（${timeoutMs}ms）`);
  timeoutError.name = "SpecTimeout";
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(timeoutError), timeoutMs);
  });
  const task = Promise.resolve().then(work);
  // 超时后原用例可能仍在运行；吞掉它后续的失败，避免未处理拒绝。
  task.catch(() => {});
  return Promise.race([task, timeout]).finally(() => clearTimeout(timer));
}

function createContext({ mp, config, session, sample, index, result }) {
  const prefix = String(index + 1).padStart(2, "0");

  async function capture(name) {
    if (!config.screenshots) return null;
    const path = await screenshot(
      mp,
      join(config.evidenceDir, "screenshots"),
      `${prefix}-${name}`,
    );
    const relative = evidenceRelativePath(config, path);
    result.screenshots.push(relative);
    return relative;
  }

  return {
    mp,
    config,
    session,
    sample,
    assert,
    sleep,
    waitFor,
    waitForPage: (expected, options) => waitForPage(mp, expected, options),
    waitForSettled,
    byTestId,
    byClass,
    byState,
    currentPage: () => currentPage(mp),
    pathIs: (page, expected) => pagePathIs(page, expected),
    reLaunch: (url, options) => reLaunch(mp, url, options),
    reLaunchAny: async (url) => {
      await mp.reLaunch(url);
      await sleep(config.routeSettleMs);
      return currentPage(mp);
    },
    switchTab: (path, options) => switchTab(mp, path, options),
    screenshot: capture,
    note: (message) => result.notes.push(String(message)),
    skip: (reason) => {
      throw new SpecSkip(String(reason));
    },
  };
}

const userSpecOffset = 0;

async function main() {
  const config = loadConfig();
  const specs = await discoverSpecs(config);
  if (config.list) {
    for (const spec of specs) log(`${spec.id}\t${spec.title}`);
    return;
  }
  if (!specs.length) {
    throw new Error(`没有匹配的 spec${config.only ? `：${config.only}` : ""}`);
  }

  if (config.build) buildMiniProgram(config);
  assertProject(config);

  log(`运行 ${specs.length} 个用例，证据目录：${config.evidenceDir}`);
  let mp = null;
  let report = null;
  const sink = { exceptions: [], consoleErrors: [], consoleWarnings: [] };

  try {
    mp = await openMiniProgram(config, { log });
    await assertMiniProgramIdentity(mp, config, { log });
    attachDiagnostics(mp, sink);

    if (config.builtApiBaseUrl && config.builtApiBaseUrl !== config.apiBaseUrl) {
      log(
        `警告：构建产物的 API 地址是 ${config.builtApiBaseUrl}，当前自动化使用 ${config.apiBaseUrl}`,
      );
    }

    const session = await ensureSession(mp, config, { log });
    const sample = await loadSampleData(config, session, { log });
    report = createReport(config, session);

    log(
      `登录方式：${session.mode}；工作小区：${
        session.hasScope ? "已绑定" : "未绑定"
      }；样本：楼栋 ${sample.building ? "有" : "无"} / 车位 ${
        sample.space ? "有" : "无"
      } / 商铺 ${sample.shop ? "有" : "无"}`,
    );

    const home = await reLaunch(mp, "/pages/building/index");
    await waitForSettled(home).catch(() => {});
    if (home.path.includes("auth/login")) {
      throw new Error("登录后仍被路由到登录页，无法开始 UI 烟测");
    }

    let abortedAt = -1;
    for (let index = 0; index < specs.length; index += 1) {
      const spec = specs[index];
      const result = {
        status: "running",
        durationMs: 0,
        startedAt: Date.now(),
        finishedAt: null,
        error: null,
        notes: [],
        screenshots: [],
        runtime: null,
      };
      const exceptionBaseline = sink.exceptions.length;
      const consoleBaseline = sink.consoleErrors.length;
      const startedAt = result.startedAt;
      const context = createContext({ mp, config, session, sample, index, result });
      let timedOut = false;

      log(`\n[${index + 1}/${specs.length}] ${spec.id} ${spec.title}`);
      try {
        await withTimeout(
          () => spec.run(context),
          config.specTimeoutMs,
          spec.title,
        );
        const newExceptions = sink.exceptions.slice(exceptionBaseline);
        if (newExceptions.length && process.env.MP_UI_ALLOW_EXCEPTIONS !== "1") {
          throw new Error(`运行期未捕获异常：\n${newExceptions.join("\n")}`);
        }
        const newConsoleErrors = sink.consoleErrors.slice(consoleBaseline);
        if (newConsoleErrors.length) {
          result.notes.push(`控制台错误 ${newConsoleErrors.length} 条：${newConsoleErrors[0]}`);
          if (process.env.MP_UI_STRICT_CONSOLE === "1") {
            throw new Error(`控制台出现错误：${newConsoleErrors[0]}`);
          }
        }
        result.status = "passed";
      } catch (error) {
        if (error?.name === "SpecSkip") {
          result.status = "skipped";
          result.notes.push(error.message);
        } else {
          if (error?.name === "SpecTimeout") timedOut = true;
          result.status = "failed";
          result.error = String(error?.stack ?? error);
          const page = await currentPage(mp).catch(() => null);
          result.runtime = page ? { path: page.path, query: page.query ?? null } : null;
          await context.screenshot("failure").catch(() => {});
        }
      } finally {
        result.finishedAt = Date.now();
        result.durationMs = result.finishedAt - startedAt;
        report.specs.push(summarizeSpec(spec, result));
        const suffix = result.notes.length ? `（${result.notes.join("；")}）` : "";
        log(
          `${result.status === "passed" ? "PASS" : result.status === "skipped" ? "SKIP" : "FAIL"} ${
            result.durationMs
          }ms${suffix}`,
        );
        if (result.error) log(result.error);
      }

      if (timedOut) {
        abortedAt = index;
        break;
      }
    }

    if (abortedAt >= 0) {
      for (const spec of specs.slice(abortedAt + 1)) {
        report.specs.push({
          id: spec.id,
          title: spec.title,
          status: "skipped",
          durationMs: 0,
          error: null,
          notes: ["前一个用例超时，未执行"],
          screenshots: [],
          runtime: null,
        });
      }
    }

    report.status = report.specs.every((spec) => spec.status !== "failed")
      ? "passed"
      : "failed";
  } catch (error) {
    if (report) {
      report.status = "failed";
      report.specs.push({
        id: "setup",
        title: "环境与会话准备",
        status: "failed",
        durationMs: 0,
        error: String(error?.stack ?? error),
        notes: [],
        screenshots: [],
        runtime: null,
      });
    }
    throw error;
  } finally {
    report ??= createReport(config, null);
    report.finishedAt = new Date().toISOString();
    if (report.status === "running") report.status = "failed";
    if (config.allureEnabled) {
      try {
        report.allure = buildAllureReport(report, config, { log });
        if (report.allure.generated) {
          log(`Allure 报告：${report.allure.reportIndex}`);
        } else {
          log(`Allure 报告未生成：${report.allure.reason ?? "未知原因"}`);
        }
      } catch (error) {
        report.allure = {
          enabled: true,
          generated: false,
          reason: String(error?.message ?? error),
        };
        log(`Allure 报告生成失败：${String(error?.message ?? error)}`);
      }
    } else {
      report.allure = { enabled: false };
    }
    const { jsonPath, markdownPath } = writeReport(config, report);
    log(`\n报告：${markdownPath}`);
    log(`JSON：${jsonPath}`);
    if (mp) {
      try {
        mp.disconnect();
      } catch {
        // 连接可能已被工具关闭。
      }
    }
  }

  if (report.status !== "passed") {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  log(`\n运行失败：${String(error?.stack ?? error)}`);
  process.exitCode = 1;
});
