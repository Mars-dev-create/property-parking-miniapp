import { createRequire } from "node:module";
import { mkdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";

import automator from "miniprogram-automator";

const require = createRequire(import.meta.url);
const miniProgramModule = require("miniprogram-automator/out/MiniProgram.js");
const MiniProgramClass = miniProgramModule.default ?? miniProgramModule;
// 开发者工具基础库经常是 dev/灰度版本，automator 的版本下限检查会误报。
MiniProgramClass.prototype.checkVersion = async function checkVersionTolerant() {};

const PRIVACY_CONSENT = {
  privacy_policy_version: "2026-08-04-v1",
  service_terms_version: "2026-08-04-v1",
  agreed: true,
};

export function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

export async function waitFor(check, options = {}) {
  const timeout = options.timeout ?? 10_000;
  const interval = options.interval ?? 250;
  const label = options.label ?? "条件";
  const startedAt = Date.now();
  let lastError = null;
  while (Date.now() - startedAt < timeout) {
    try {
      const value = await check();
      if (value) return value;
    } catch (error) {
      lastError = error;
    }
    await sleep(interval);
  }
  const suffix = lastError ? `；最后一次错误：${String(lastError.message ?? lastError)}` : "";
  throw new Error(`等待超时（${timeout}ms）：${label}${suffix}`);
}

export async function connectWithRetry(endpoint, options = {}) {
  const attempts = options.attempts ?? 12;
  const interval = options.interval ?? 3_000;
  let lastError = null;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      return await automator.connect({ wsEndpoint: endpoint });
    } catch (error) {
      lastError = error;
      options.onRetry?.(attempt, error);
      if (attempt < attempts) await sleep(interval);
    }
  }
  throw new Error(
    `无法连接微信开发者工具自动化端口 ${endpoint}。请确认开发者工具已登录、项目已开启自动化，并检查端口。原始错误：${String(
      lastError?.message ?? lastError,
    )}`,
  );
}

export async function openMiniProgram(config, logger = console) {
  if (config.wsEndpoint) {
    logger.log(`连接已有自动化端口：${config.wsEndpoint}`);
    return connectWithRetry(config.wsEndpoint, {
      onRetry: (attempt, error) =>
        logger.log(`连接重试 ${attempt}：${String(error.message ?? error).slice(0, 120)}`),
    });
  }

  if (!config.cliPath) {
    throw new Error(
      "未找到微信开发者工具 CLI。请安装开发者工具，或设置 WECHAT_DEVTOOLS_CLI 指向 cli/cli.bat。",
    );
  }

  const defaultEndpoint = `ws://127.0.0.1:${config.automationPort}`;
  if (!config.build) {
    // 复用模式优先接上已开启的窗口，避免每次烟测都新开一个项目窗口。
    try {
      const existing = await connectWithRetry(defaultEndpoint, {
        attempts: 1,
        interval: 0,
      });
      logger.log(`复用已开启的自动化端口：${defaultEndpoint}`);
      return existing;
    } catch {
      // 没有可复用窗口，继续启动。
    }
  }

  const ports = Array.from({ length: 10 }, (_, offset) => config.automationPort + offset);
  let lastError = null;
  for (const port of ports) {
    logger.log(
      `启动微信开发者工具自动化：${config.projectPath}（端口 ${port}）`,
    );
    try {
      return await automator.launch({
        cliPath: config.cliPath,
        projectPath: config.projectPath,
        port,
        trustProject: true,
        timeout: config.launchTimeoutMs,
      });
    } catch (error) {
      lastError = error;
      logger.log(
        `端口 ${port} 启动失败：${String(error.message ?? error).slice(0, 160)}`,
      );
    }
  }

  logger.log("没有可用端口，回退连接已开启的默认自动化端口（可能仍在运行旧构建）");
  try {
    return await connectWithRetry(defaultEndpoint, {
      attempts: 3,
      interval: 2_000,
    });
  } catch {
    throw new Error(
      [
        "微信开发者工具自动化启动失败。",
        "请确认：",
        "1. 开发者工具已登录且能打开该小程序项目；",
        "2. 设置 → 安全设置 → 服务端口 已开启；",
        `3. 项目路径存在：${config.projectPath}；`,
        "4. 没有其他自动化会话占用端口。",
        `原始错误：${String(lastError?.message ?? lastError)}`,
      ].join("\n"),
    );
  }
}

export async function assertMiniProgramIdentity(
  miniProgram,
  config,
  logger = console,
) {
  let expectedAppId = "";
  try {
    const projectConfig = JSON.parse(
      readFileSync(join(config.projectPath, "project.config.json"), "utf8"),
    );
    expectedAppId = String(projectConfig.appid ?? "");
  } catch {
    logger.log("未读取到 project.config.json appid，跳过项目身份校验");
    return;
  }
  if (!expectedAppId) {
    logger.log("project.config.json 缺少 appid，跳过项目身份校验");
    return;
  }

  let account = null;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    account = await miniProgram
      .callWxMethod("getAccountInfoSync")
      .catch(() => null);
    if (account?.miniProgram?.appId) break;
    await sleep(500);
  }
  const actualAppId = String(account?.miniProgram?.appId ?? "");
  if (!actualAppId) {
    logger.log("开发者工具没有返回 appId，跳过项目身份校验");
    return;
  }
  if (actualAppId !== expectedAppId) {
    throw new Error(
      `自动化连接到了其他小程序项目：期望 ${expectedAppId}，实际 ${actualAppId}。请关闭占用端口的窗口后重试。`,
    );
  }
  logger.log(`项目身份校验通过：${actualAppId}`);
}

export function attachDiagnostics(miniProgram, sink) {
  const normalize = (error) => {
    if (!error) return "未知异常";
    if (typeof error === "string") return error;
    return String(error.message ?? error.reason ?? JSON.stringify(error)).slice(0, 2_000);
  };
  miniProgram.on("exception", (error) => {
    sink.exceptions.push(normalize(error));
  });
  miniProgram.on("console", (entry) => {
    const level = String(entry?.level ?? "").toLowerCase();
    const message = (entry?.args ?? [])
      .map((arg) => (typeof arg === "string" ? arg : JSON.stringify(arg)))
      .join(" ")
      .slice(0, 2_000);
    if (level === "error") sink.consoleErrors.push(message);
    else if (level === "warn" || level === "warning") sink.consoleWarnings.push(message);
  });
  return sink;
}

export async function currentPage(miniProgram) {
  try {
    return await miniProgram.currentPage();
  } catch {
    return null;
  }
}

export function normalizePath(value) {
  return String(value ?? "")
    .replace(/^\/+/, "")
    .replace(/\/+$/, "");
}

export function pagePathIs(page, expected) {
  return normalizePath(page?.path) === normalizePath(expected);
}

export async function waitForPage(miniProgram, expected, options = {}) {
  const timeout = options.timeout ?? 15_000;
  const matches =
    typeof expected === "function" ? expected : (page) => pagePathIs(page, expected);
  return waitFor(
    async () => {
      const page = await currentPage(miniProgram);
      return page && matches(page) ? page : null;
    },
    { timeout, interval: 300, label: options.label ?? "目标页面" },
  );
}

export async function reLaunch(miniProgram, url, options = {}) {
  const expectedPath = options.expectedPath ?? url.split("?")[0];
  await miniProgram.reLaunch(url);
  await sleep(options.settleMs ?? 500);
  return waitForPage(miniProgram, expectedPath, {
    timeout: options.timeout ?? 15_000,
    label: `页面 ${expectedPath}`,
  });
}

export async function switchTab(miniProgram, path, options = {}) {
  await miniProgram.switchTab(path);
  await sleep(options.settleMs ?? 500);
  return waitForPage(miniProgram, path, {
    timeout: options.timeout ?? 15_000,
    label: `Tab ${path}`,
  });
}

async function queryInComponents(page, selector, depth = 0) {
  if (depth > 4) return null;
  let components = [];
  try {
    components = await page.$$("component");
  } catch {
    return null;
  }
  for (const component of components) {
    try {
      const found = await component.$(selector);
      if (found) return found;
    } catch {
      // 继续查下一个组件。
    }
    const nested = await queryInComponents(component, selector, depth + 1);
    if (nested) return nested;
  }
  return null;
}

export async function byTestId(page, testId) {
  if (!page) return null;
  const selector = `[data-testid="${testId}"]`;
  try {
    const direct = await page.$(selector);
    if (direct) return direct;
  } catch {
    // 自定义组件内部节点需要继续向下查。
  }
  return queryInComponents(page, selector);
}

export async function byClass(page, className) {
  if (!page) return null;
  const selector = `.${className}`;
  try {
    const direct = await page.$(selector);
    if (direct) return direct;
  } catch {
    // 自定义组件内部节点需要继续向下查。
  }
  return queryInComponents(page, selector);
}

export async function elementText(element) {
  if (!element) return "";
  try {
    return (await element.text()) ?? "";
  } catch {
    return "";
  }
}

async function collect(node, selector, results, depth = 0) {
  if (depth > 5) return results;
  try {
    const found = await node.$$(selector);
    if (Array.isArray(found)) results.push(...found);
  } catch {
    // 当前层没有匹配节点。
  }
  try {
    const components = await node.$$("component");
    for (const component of components) {
      await collect(component, selector, results, depth + 1);
    }
  } catch {
    // 没有子组件。
  }
  return results;
}

export async function allBySelector(page, selector) {
  if (!page) return [];
  const results = [];
  await collect(page, selector, results);
  return results;
}

export async function allByClass(page, className) {
  return allBySelector(page, `.${className}`);
}

export async function allByTestIdPrefix(page, prefix) {
  return allBySelector(page, `[data-testid^="${prefix}"]`);
}

export async function byText(page, text, className = "") {
  const candidates = className
    ? await allByClass(page, className)
    : await allBySelector(page, "text");
  for (const candidate of candidates) {
    if ((await elementText(candidate)).trim() === text) {
      return candidate;
    }
  }
  return null;
}

export async function tapByText(page, text, className = "") {
  const target = await byText(page, text, className);
  if (!target) return false;
  await target.tap();
  return true;
}

export async function tapButtonByText(page, text) {
  const buttons = [
    ...(await allByClass(page, "app-button")),
    ...(await allByClass(page, "bottom-button")),
  ];
  for (const button of buttons) {
    if ((await elementText(button)).trim() === text) {
      await button.tap();
      return true;
    }
  }
  return false;
}

export async function confirmNativeModal(miniProgram) {
  try {
    await miniProgram.native().confirmModal();
    return true;
  } catch {
    return false;
  }
}

export async function tapTestId(page, testId) {
  const target = await byTestId(page, testId);
  if (!target) return false;
  if (target.tagName === "component") {
    try {
      const inner = await target.$(".app-button");
      if (inner) {
        await inner.tap();
        return true;
      }
    } catch {
      // 不是 AppButton 或内部节点不可直达，退回点击组件本身。
    }
  }
  await target.tap();
  return true;
}

export async function tapClass(page, className) {
  const target = await byClass(page, className);
  if (!target) return false;
  if (target.tagName === "component") {
    try {
      const inner = await target.$(".app-button");
      if (inner) {
        await inner.tap();
        return true;
      }
    } catch {
      // 不是 AppButton，退回点击组件本身。
    }
  }
  await target.tap();
  return true;
}

export async function byState(page, kind) {
  return byTestId(page, `app-state-${kind}`);
}

export async function waitForState(page, kind, options = {}) {
  return waitFor(() => byState(page, kind), {
    timeout: options.timeout ?? 20_000,
    interval: 300,
    label: `状态 ${kind}`,
  });
}

export async function waitForSettled(page, options = {}) {
  await waitFor(
    async () => {
      const loading = await byState(page, "loading");
      return loading ? null : true;
    },
    { timeout: options.timeout ?? 25_000, interval: 300, label: "页面加载结束" },
  );
  await sleep(options.settleMs ?? 400);
}

export async function assertNoErrorState(page, label) {
  const errorState = await byState(page, "error");
  if (errorState) {
    const text = (await elementText(errorState)).trim();
    throw new Error(`${label} 出现错误态：${text || "（无文案）"}`);
  }
}

async function countViews(node, depth = 0) {
  if (depth > 6) return 0;
  try {
    const views = await node.$$("view");
    if (Array.isArray(views) && views.length) return views.length;
  } catch {
    // 继续查找子组件。
  }
  let total = 0;
  try {
    const components = await node.$$("component");
    for (const component of components) {
      total += await countViews(component, depth + 1);
    }
  } catch {
    // 没有子组件。
  }
  return total;
}

export async function nodeCount(page) {
  return countViews(page);
}

export async function waitForContent(page, label, timeout = 15_000) {
  await waitFor(async () => (await nodeCount(page)) > 0, {
    timeout,
    interval: 300,
    label: `${label} 内容`,
  });
}

export async function assertPageHasContent(page, label) {
  const count = await nodeCount(page);
  assert(count >= 1, `${label} 页面几乎是空白的（view 节点数 ${count}）`);
}

export async function readStorage(miniProgram, key) {
  try {
    return await miniProgram.callWxMethod("getStorageSync", key);
  } catch {
    return null;
  }
}

export async function writeStorage(miniProgram, key, value) {
  await miniProgram.callWxMethod("setStorageSync", key, value);
}

export async function waitForAppSession(miniProgram, timeout = 20_000) {
  return waitFor(
    async () => {
      try {
        return await miniProgram.evaluate(function () {
          const store = getApp()?.$vm?.$pinia?._s?.get("session");
          if (!store) return false;
          return Boolean(
            store.userId &&
              store.accessToken &&
              typeof store.expiresAt === "number" &&
              store.expiresAt > Date.now(),
          );
        });
      } catch {
        return false;
      }
    },
    { timeout, interval: 500, label: "App.onLaunch 恢复登录态" },
  );
}

export async function resetRuntimeSession(miniProgram, logger = console) {
  try {
    await miniProgram.evaluate(function () {
      const app = getApp();
      const stores = app?.$vm?.$pinia?._s;
      if (!stores) return false;
      stores.get("session")?.clearSession?.();
      stores.get("scope")?.clearScope?.();
      return true;
    });
  } catch (error) {
    logger.log(`清理运行时会话失败：${String(error.message ?? error)}`);
  }
}

export async function screenshot(miniProgram, directory, name) {
  mkdirSync(directory, { recursive: true });
  const safeName = name.replace(/[^a-zA-Z0-9._-]+/g, "-");
  const path = join(directory, `${safeName}.png`);
  await miniProgram.screenshot({ path });
  return path;
}

export function evidenceRelativePath(config, path) {
  return relative(config.evidenceDir, path).split("\\").join("/");
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers ?? {}),
    },
    signal: AbortSignal.timeout(options.timeoutMs ?? 20_000),
  });
  const text = await response.text();
  let payload = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const code = payload?.error?.code ?? payload?.detail?.code ?? "";
    const message = payload?.error?.message ?? payload?.detail?.message ?? "";
    const error = new Error(
      `${options.method ?? "GET"} ${url} -> ${response.status}${code ? ` ${code}` : ""}${
        message ? `：${message}` : ""
      }`,
    );
    error.status = response.status;
    error.payload = payload;
    throw error;
  }
  return payload;
}

async function apiGet(config, accessToken, path) {
  return requestJson(`${config.apiBaseUrl}${path}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
  });
}

async function apiPost(config, accessToken, path, body) {
  return requestJson(`${config.apiBaseUrl}${path}`, {
    method: "POST",
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    body: JSON.stringify(body),
  });
}

async function loginWithWechatCode(config, code) {
  const payload = await apiPost(config, "", "/auth/wechat/login", {
    code,
    privacy_consent: {
      ...PRIVACY_CONSENT,
      consented_at: new Date().toISOString(),
    },
  });
  return payload?.data ?? payload;
}

export async function listScopes(config, accessToken) {
  const payload = await apiGet(config, accessToken, "/auth/session/scopes");
  return payload?.data ?? [];
}

async function bindScope(config, accessToken, scope) {
  const payload = await apiPost(config, accessToken, "/auth/session/scope", {
    tenant_id: scope.tenant_id,
    community_id: scope.community_id,
  });
  return payload?.data ?? payload;
}

async function sessionSummary(config, accessToken) {
  const payload = await apiGet(config, accessToken, "/auth/session");
  return payload?.data ?? null;
}

async function refreshAccessToken(config, refreshToken) {
  const payload = await apiPost(config, "", "/auth/refresh", {
    refresh_token: refreshToken,
  });
  return payload?.data ?? payload;
}

async function readAppScope(miniProgram) {
  try {
    return await miniProgram.evaluate(function () {
      const store = getApp()?.$vm?.$pinia?._s?.get("scope");
      if (!store?.tenantId || !store?.communityId) return null;
      return {
        tenant_id: store.tenantId,
        community_id: store.communityId,
      };
    });
  } catch {
    return null;
  }
}

async function createHarnessSession(
  miniProgram,
  config,
  preferredScope,
  logger = console,
) {
  const loginResult = await miniProgram.callWxMethod("login");
  const code = loginResult?.code ?? loginResult?.data?.code;
  if (!code) {
    throw new Error("wx.login 未返回 code，无法建立自动化 API 会话");
  }
  const data = await loginWithWechatCode(config, code);
  if (!data?.access_token) {
    throw new Error("自动化 API 登录响应缺少 access_token");
  }

  let scopes = [];
  let summary = null;
  try {
    scopes = await listScopes(config, data.access_token);
    const target =
      (preferredScope &&
        scopes.find(
          (scope) =>
            scope.tenant_id === preferredScope.tenant_id &&
            scope.community_id === preferredScope.community_id,
        )) ||
      scopes[0];
    if (target) {
      await bindScope(config, data.access_token, target);
      summary = await sessionSummary(config, data.access_token);
    }
  } catch (error) {
    logger.log(`自动化 API 会话绑定小区失败：${error.status ?? "network"}`);
  }

  return {
    accessToken: data.access_token,
    userId: data.user?.id ?? summary?.user_id ?? null,
    requiresOnboarding:
      Boolean(data.user?.requires_onboarding) || scopes.length === 0,
    hasScope: Boolean(summary?.tenant_id && summary?.community_id),
    scopeCount: scopes.length,
    scope: summary?.tenant_id
      ? {
          tenantId: summary.tenant_id,
          communityId: summary.community_id,
        }
      : null,
    roles: summary?.role_codes ?? [],
    permissions: summary?.permissions ?? [],
  };
}

export async function ensureSession(miniProgram, config, logger = console) {
  const notes = [];
  let data = null;
  let mode = null;

  const stored = await readStorage(miniProgram, config.sessionStorageKey);
  if (stored?.refreshToken) {
    try {
      data = await refreshAccessToken(config, stored.refreshToken);
      mode = "refresh";
      logger.log("已刷新开发者工具内的本地登录态");
    } catch (error) {
      notes.push(`本地登录态失效（${error.status ?? "network"}），改用 wx.login`);
      logger.log(notes.at(-1));
    }
  }

  if (!data) {
    const loginResult = await miniProgram.callWxMethod("login");
    const code = loginResult?.code ?? loginResult?.data?.code;
    if (!code) {
      throw new Error("wx.login 未返回 code，无法建立小程序会话");
    }
    data = await loginWithWechatCode(config, code);
    mode = "wx-login";
    logger.log("已通过 wx.login 建立小程序会话");
  }

  if (!data?.access_token || !data?.refresh_token) {
    throw new Error("登录响应缺少 access_token 或 refresh_token");
  }
  const refreshExpiresAt = Date.parse(data.refresh_expires_at);
  if (!Number.isFinite(refreshExpiresAt)) {
    throw new Error("登录响应包含无效的 refresh_expires_at");
  }
  await writeStorage(miniProgram, config.sessionStorageKey, {
    refreshToken: data.refresh_token,
    refreshExpiresAt,
  });
  await resetRuntimeSession(miniProgram, logger);
  logger.log("进入楼栋首页触发真实的会话恢复链路");
  await reLaunch(miniProgram, "/pages/building/index");
  try {
    await waitForAppSession(miniProgram);
  } catch (error) {
    throw new Error(`楼栋首页没有建立可用会话：${error.message}`);
  }

  const appScope = await readAppScope(miniProgram);
  let harness = null;
  try {
    harness = await createHarnessSession(
      miniProgram,
      config,
      appScope,
      logger,
    );
    logger.log("自动化只读 API 会话已建立");
  } catch (error) {
    notes.push(`自动化 API 会话不可用：${String(error.message ?? error)}`);
    logger.log(notes.at(-1));
  }

  return {
    authenticated: true,
    mode,
    userId: harness?.userId ?? null,
    requiresOnboarding: harness?.requiresOnboarding ?? false,
    hasScope: harness?.hasScope ?? false,
    scopeCount: harness?.scopeCount ?? 0,
    scope: harness?.scope ?? null,
    roles: harness?.roles ?? [],
    permissions: harness?.permissions ?? [],
    accessToken: harness?.accessToken ?? null,
    notes,
  };
}

async function safeLoad(loader, fallback = null, label = "", logger = console) {
  try {
    return await loader();
  } catch (error) {
    if (label) {
      logger.log(
        `样本接口失败：${label}（${error.status ?? "network"}）`,
      );
    }
    return fallback;
  }
}

export async function loadSampleData(config, session, logger = console) {
  const samples = {
    building: null,
    buildings: [],
    room: null,
    shop: null,
    shops: [],
    ledger: null,
    space: null,
    scopes: [],
    groups: [],
    group: null,
    notes: [],
  };
  if (!session.accessToken) return samples;

  const buildings = await safeLoad(
    () => apiGet(config, session.accessToken, "/buildings?page_size=20"),
    null,
    "楼栋列表",
    logger,
  );
  samples.buildings = buildings?.data?.items ?? [];
  const building = samples.buildings[0] ?? null;
  if (building) {
    samples.building = building;
    const detail = await safeLoad(
      () =>
        apiGet(
          config,
          session.accessToken,
          `/buildings/${building.building_id}`,
        ),
      null,
      "楼栋详情",
      logger,
    );
    const unit = detail?.data?.units?.[0] ?? null;
    if (unit) {
      const rooms = await safeLoad(
        () =>
          apiGet(
            config,
            session.accessToken,
            `/units/${unit.unit_id}/rooms?page_size=20`,
          ),
        null,
        "户号列表",
        logger,
      );
      samples.room = rooms?.data?.items?.[0] ?? null;
    }
  }

  const shops = await safeLoad(
    () => apiGet(config, session.accessToken, "/shops?page_size=20"),
    null,
    "商铺列表",
    logger,
  );
  samples.shops = shops?.data?.items ?? [];
  samples.shop = samples.shops[0] ?? null;

  const ledgers = await safeLoad(
    () => apiGet(config, session.accessToken, "/parking-ledgers?page_size=20"),
    null,
    "车库列表",
    logger,
  );
  const ledgerItems = ledgers?.data?.items ?? [];
  samples.ledger =
    ledgerItems.find((item) => (item.total_spaces ?? 0) > 0) ??
    ledgerItems[0] ??
    null;
  if (samples.ledger) {
    const layout = await safeLoad(
      () =>
        apiGet(
          config,
          session.accessToken,
          `/parking-ledgers/${samples.ledger.ledger_id}/layout?page_size=1`,
        ),
      null,
      "车位布局",
      logger,
    );
    samples.space = layout?.data?.items?.[0] ?? null;
  }

  samples.scopes = await safeLoad(
    () => listScopes(config, session.accessToken),
    [],
    "可用小区",
    logger,
  );

  const groups = await safeLoad(
    () => apiGet(config, session.accessToken, "/groups?page_size=20"),
    null,
    "群组列表",
    logger,
  );
  samples.groups = groups?.data?.groups ?? [];
  samples.group =
    samples.groups.find((item) => item.status === "active") ??
    samples.groups[0] ??
    null;

  if (!samples.building && !samples.shop) {
    samples.notes.push("当前小区没有可用的楼栋/商铺样本");
  }
  logger.log(
    `样本数据：楼栋 ${samples.building ? "有" : "无"}，户号 ${samples.room ? "有" : "无"}，商铺 ${
      samples.shop ? "有" : "无"
    }，车库 ${samples.ledger ? "有" : "无"}，车位 ${samples.space ? "有" : "无"}`,
  );
  return samples;
}
