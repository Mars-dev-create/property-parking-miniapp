import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const apiBaseUrl =
  process.env.VITE_API_BASE_URL?.trim() ||
  "https://api.wucetong.ltd/api/v1";

if (!apiBaseUrl.startsWith("https://")) {
  throw new Error(
    "微信开发者工具联调构建必须使用 HTTPS API 地址，请设置 VITE_API_BASE_URL",
  );
}

const command = process.platform === "win32" ? "pnpm.cmd" : "pnpm";
const result = spawnSync(
  command,
  ["exec", "uni", "build", "-p", "mp-weixin", ...process.argv.slice(2)],
  {
    env: {
      ...process.env,
      VITE_APP_ENV: "staging",
      VITE_API_BASE_URL: apiBaseUrl,
      VITE_WECHAT_LOGIN_ENABLED: "true",
      VITE_DEV_LOGIN_ENABLED: "false",
      VITE_H5_PREVIEW_ENABLED: "false",
      // 微信审核要求「先体验功能，再自行选择授权登录」：正式小程序开启游客浏览。
      VITE_GUEST_BROWSE_ENABLED: "true",
      VITE_VIP_ENABLED: "false",
    },
    shell: process.platform === "win32",
    stdio: "inherit",
  },
);

if (result.error) throw result.error;
if (result.status !== 0) process.exit(result.status ?? 1);

const envFile = new URL("../dist/build/mp-weixin/config/env.js", import.meta.url);
const generatedConfig = readFileSync(envFile, "utf8");
if (
  !generatedConfig.includes('environment:"staging"') ||
  !/apiBaseUrl:\s*\(\s*[A-Za-z_$][\w$]*\s*=\s*"https:\/\//.test(generatedConfig) ||
  !generatedConfig.includes('wechatLoginEnabled:e("true")')
) {
  throw new Error(
    "微信开发者工具构建产物配置异常：必须是 staging、HTTPS API 且开启微信登录",
  );
}

const outputDirectory = fileURLToPath(new URL("../dist/build/mp-weixin/", import.meta.url));

const appConfig = JSON.parse(
  readFileSync(join(outputDirectory, "app.json"), "utf8"),
);
const subpackageRoots = (appConfig.subPackages ?? []).map(({ root }) => root);
const packageBudgetBytes = 1_500_000;

function mainPackageSize(directory, rootDirectory) {
  return readdirSync(directory, { withFileTypes: true }).reduce((total, entry) => {
    const entryPath = join(directory, entry.name);
    const outputPath = relative(rootDirectory, entryPath).split(sep).join("/");
    if (subpackageRoots.some((root) => outputPath === root || outputPath.startsWith(`${root}/`))) {
      return total;
    }
    return total + (entry.isDirectory()
      ? mainPackageSize(entryPath, rootDirectory)
      : statSync(entryPath).size);
  }, 0);
}

const mainPackageBytes = mainPackageSize(outputDirectory, outputDirectory);
if (!subpackageRoots.length || mainPackageBytes >= packageBudgetBytes) {
  throw new Error(
    `微信主包超出上传预算：${mainPackageBytes} bytes，必须配置分包并低于 ${packageBudgetBytes} bytes`,
  );
}

console.log(
  `微信开发者工具构建配置已确认：staging / HTTPS API / 微信登录已开启；主包 ${mainPackageBytes} bytes。`,
);
