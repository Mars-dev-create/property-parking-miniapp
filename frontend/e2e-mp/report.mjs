import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { publicConfig } from "./config.mjs";

function durationLabel(ms) {
  if (!Number.isFinite(ms)) return "-";
  if (ms < 1_000) return `${ms}ms`;
  return `${(ms / 1_000).toFixed(1)}s`;
}

export function createReport(config, session) {
  return {
    runId: config.runId,
    startedAt: new Date().toISOString(),
    finishedAt: null,
    status: "running",
    config: publicConfig(config),
    session: session
      ? {
          mode: session.mode,
          requiresOnboarding: session.requiresOnboarding,
          hasScope: session.hasScope,
          scopeCount: session.scopeCount,
          roles: session.roles,
          permissionCount: session.permissions.length,
          notes: session.notes,
        }
      : null,
    specs: [],
  };
}

export function summarizeSpec(spec, result) {
  return {
    id: spec.id,
    title: spec.title,
    status: result.status,
    durationMs: result.durationMs,
    startedAt: result.startedAt ?? null,
    finishedAt: result.finishedAt ?? null,
    error: result.error ?? null,
    notes: result.notes ?? [],
    screenshots: result.screenshots ?? [],
    runtime: result.runtime ?? null,
  };
}

function renderMarkdown(report) {
  const lines = [
    `# 微信小程序 UI 自动化：${report.runId}`,
    "",
    `- 状态：**${report.status}**`,
    `- 开始：${report.startedAt}`,
    `- 结束：${report.finishedAt ?? "-"}`,
    `- 构建产物：\`${report.config.projectPath}\``,
    `- API：\`${report.config.apiBaseUrl}\``,
    `- 自动化端口：${report.config.wsEndpoint ?? `ws://127.0.0.1:${report.config.automationPort}`}`,
    "",
  ];

  if (report.session) {
    lines.push(
      "## 会话",
      "",
      `- 登录方式：${report.session.mode}`,
      `- 工作小区：${report.session.hasScope ? "已绑定" : "未绑定"}`,
      `- 角色：${report.session.roles.join(", ") || "-"}`,
      `- 权限数：${report.session.permissionCount}`,
    );
    if (report.session.notes?.length) {
      lines.push(`- 备注：${report.session.notes.join("；")}`);
    }
    lines.push("");
  }

  lines.push("## 用例", "", "| 用例 | 状态 | 耗时 | 证据 |", "| --- | --- | --- | --- |");
  for (const spec of report.specs) {
    const evidence = spec.screenshots.length
      ? spec.screenshots.map((item) => `\`${item}\``).join("<br>")
      : "-";
    lines.push(
      `| ${spec.id} ${spec.title} | ${spec.status} | ${durationLabel(spec.durationMs)} | ${evidence} |`,
    );
  }
  lines.push("");

  const failed = report.specs.filter((spec) => spec.status === "failed");
  if (failed.length) {
    lines.push("", "## 失败详情", "");
    for (const spec of failed) {
      lines.push(`### ${spec.id} ${spec.title}`, "", "```text", spec.error, "```", "");
    }
  }

  const notes = report.specs.flatMap((spec) =>
    spec.notes.map((note) => `- ${spec.id}: ${note}`),
  );
  if (notes.length) {
    lines.push("## 备注", "", ...notes, "");
  }

  lines.push(
    "## 说明",
    "",
    "- 本报告只包含只读烟测，不创建、修改或删除业务数据。",
    "- 登录令牌不写入报告、截图或日志。",
    "- 微信开发者工具自动化需要 GUI 环境；Linux/无头 CI 无法执行本轨。",
    "",
  );
  return lines.join("\n");
}

export function writeReport(config, report) {
  mkdirSync(config.evidenceDir, { recursive: true });
  const jsonPath = join(config.evidenceDir, "summary.json");
  const markdownPath = join(config.evidenceDir, "summary.md");
  writeFileSync(jsonPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
  writeFileSync(markdownPath, renderMarkdown(report), "utf8");
  return { jsonPath, markdownPath };
}
