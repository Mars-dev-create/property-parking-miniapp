import { afterEach, describe, expect, it, vi } from "vitest";

import {
  developmentPersonas,
  getDevelopmentPersona,
  developmentPersonaList,
} from "../src/pages/auth/login/development-personas";

/** 身份清单按构建期开关返回：测试里通过环境桩分别验证开发与生产行为。 */
async function loadWith(env: { appEnv: string; devLogin: string }) {
  vi.resetModules();
  vi.stubEnv("VITE_APP_ENV", env.appEnv);
  vi.stubEnv("VITE_DEV_LOGIN_ENABLED", env.devLogin);
  return await import("../src/pages/auth/login/development-personas");
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("H5 development personas", () => {
  it("开发构建里以负责人（专业版）作为第一条真实会话路径", async () => {
    const module = await loadWith({ appEnv: "development", devLogin: "true" });
    expect(module.developmentPersonaList()[0]).toMatchObject({
      value: "owner_pro",
      label: "负责人（专业版）",
    });
    expect(module.developmentPersonas[0]).toMatchObject({
      value: "owner_pro",
      label: "负责人（专业版）",
    });
  });

  it("清单固定为 13 个身份并拒绝任意代号", async () => {
    const module = await loadWith({ appEnv: "development", devLogin: "true" });
    expect(module.developmentPersonaList()).toHaveLength(13);
    expect(module.getDevelopmentPersona("resident_101")?.scope).toContain("本人");
    expect(module.getDevelopmentPersona("new_owner")?.scope).toContain("尚未创建");
    expect(module.getDevelopmentPersona("new_member")?.scope).toContain("尚未加入");
    expect(module.getDevelopmentPersona("new_team_member")?.scope).toContain("尚未加入");
    expect(module.getDevelopmentPersona("super_admin")).toBeUndefined();
  });

  it("生产构建里清单为空，身份字面量不进产物", async () => {
    const module = await loadWith({ appEnv: "production", devLogin: "true" });
    expect(module.developmentPersonaList()).toEqual([]);
    expect(module.developmentPersonas).toEqual([]);
  });
});
