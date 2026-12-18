import { afterEach, describe, expect, it, vi } from "vitest";

import {
  isDevelopmentLoginAvailable,
  resolveWechatLoginCapability,
} from "../src/services/wechat";

describe("WeChat login capability", () => {
  it("marks H5 and other unsupported platforms unavailable", () => {
    expect(
      resolveWechatLoginCapability({
        isWechatMiniProgram: false,
        enabled: true,
      }),
    ).toMatchObject({
      status: "unsupported-platform",
      available: false,
      title: "微信登录暂不可用",
    });
  });

  it("marks a disabled mini-program provider unavailable", () => {
    expect(
      resolveWechatLoginCapability({
        isWechatMiniProgram: true,
        enabled: false,
      }),
    ).toMatchObject({ status: "provider-disabled", available: false });
  });

  it("only enables login when platform and configuration both allow it", () => {
    expect(
      resolveWechatLoginCapability({
        isWechatMiniProgram: true,
        enabled: true,
      }),
    ).toMatchObject({ status: "available", available: true });
  });

  it("keeps development login off unless both environment flags allow it", () => {
    vi.stubEnv("VITE_APP_ENV", "development");
    vi.stubEnv("VITE_DEV_LOGIN_ENABLED", "false");
    expect(isDevelopmentLoginAvailable()).toBe(false);

    vi.stubEnv("VITE_DEV_LOGIN_ENABLED", "true");
    expect(isDevelopmentLoginAvailable()).toBe(true);

    vi.stubEnv("VITE_APP_ENV", "production");
    expect(isDevelopmentLoginAvailable()).toBe(false);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });
});
