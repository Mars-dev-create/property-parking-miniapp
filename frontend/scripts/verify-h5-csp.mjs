import fs from "node:fs/promises";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(scriptDirectory, "..");
const buildRoot = path.join(frontendRoot, "dist", "build", "h5");
const h5Origin = "https://h5.joesix.cloud";
const apiOrigin = "https://api.joesix.cloud";
const imageCdnOrigin = "https://cdn.dcloud.net.cn";
const csp = [
  "default-src 'self'",
  "base-uri 'self'",
  "object-src 'none'",
  "frame-ancestors 'self'",
  "form-action 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  `img-src 'self' data: blob: ${imageCdnOrigin}`,
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigin}`,
  "media-src 'self' blob:",
  "worker-src 'self' blob:",
  "manifest-src 'self'",
  "upgrade-insecure-requests",
].join("; ");
const securityHeaders = {
  "Content-Security-Policy": csp,
  "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Strict-Transport-Security": "max-age=15552000",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "SAMEORIGIN",
};
const mimeTypes = new Map([
  [".css", "text/css; charset=utf-8"],
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".json", "application/json; charset=utf-8"],
  [".png", "image/png"],
  [".svg", "image/svg+xml"],
  [".woff", "font/woff"],
  [".woff2", "font/woff2"],
]);
const transparentPng = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

async function existingBuildPath(pathname) {
  const decoded = decodeURIComponent(pathname);
  const candidate = path.resolve(buildRoot, `.${decoded}`);
  if (candidate !== buildRoot && !candidate.startsWith(`${buildRoot}${path.sep}`)) {
    throw new Error("H5 request escaped the build directory");
  }
  try {
    if ((await fs.stat(candidate)).isFile()) {
      return candidate;
    }
  } catch (error) {
    if (error?.code !== "ENOENT") {
      throw error;
    }
  }
  return path.join(buildRoot, "index.html");
}

async function verifyPage(context, targetUrl) {
  const violations = [];
  const pageErrors = [];
  const page = await context.newPage();
  page.on("console", (message) => {
    if (message.text().startsWith("__CSP_VIOLATION__")) {
      violations.push(message.text());
    }
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(targetUrl, { waitUntil: "networkidle" });
  await page.locator("#app").waitFor({ state: "attached" });
  const bodyText = await page.locator("body").innerText();
  if (!bodyText.includes("物业管理助手") && !bodyText.includes("微信")) {
    throw new Error(`application shell did not render for ${targetUrl}`);
  }
  if (violations.length) {
    throw new Error(`CSP violation for ${targetUrl}: ${violations.join(" | ")}`);
  }
  if (pageErrors.length) {
    throw new Error(`page error for ${targetUrl}: ${pageErrors.join(" | ")}`);
  }
  await page.close();
}

await fs.access(path.join(buildRoot, "index.html"));
const unexpectedOrigins = new Set();
const browser = await chromium.launch({ headless: true });
try {
  const context = await browser.newContext({ serviceWorkers: "block" });
  await context.addInitScript(() => {
    window.addEventListener("securitypolicyviolation", (event) => {
      console.error(
        `__CSP_VIOLATION__${event.violatedDirective}:${event.blockedURI || "inline"}`,
      );
    });
  });
  await context.route("**/*", async (route) => {
    const requestUrl = new URL(route.request().url());
    if (requestUrl.origin === h5Origin) {
      const filePath = await existingBuildPath(requestUrl.pathname);
      const contentType = mimeTypes.get(path.extname(filePath)) ?? "application/octet-stream";
      await route.fulfill({
        status: 200,
        contentType,
        headers: securityHeaders,
        body: await fs.readFile(filePath),
      });
      return;
    }
    if (requestUrl.origin === apiOrigin) {
      await route.fulfill({
        status: 401,
        contentType: "application/json; charset=utf-8",
        headers: { "Access-Control-Allow-Origin": h5Origin },
        body: JSON.stringify({
          error: { code: "AUTH_REQUIRED", message: "请先登录" },
          request_id: "csp-browser-check",
        }),
      });
      return;
    }
    if (requestUrl.origin === imageCdnOrigin) {
      await route.fulfill({ status: 200, contentType: "image/png", body: transparentPng });
      return;
    }
    unexpectedOrigins.add(requestUrl.origin);
    await route.abort("blockedbyclient");
  });

  await verifyPage(context, `${h5Origin}/`);
  await verifyPage(context, `${h5Origin}/pages/workbench/index`);
  await context.close();
} finally {
  await browser.close();
}

if (unexpectedOrigins.size) {
  throw new Error(`unexpected H5 network origins: ${[...unexpectedOrigins].sort().join(", ")}`);
}
console.log("PASS production H5 CSP browser verification");
