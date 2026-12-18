import { describe, expect, it } from "vitest";

import {
  canStartWechatLogin,
  getLoginBlockedMessage,
  getPostLoginNavigation,
} from "../src/pages/auth/login/model";


describe("WeChat login privacy gate", () => {
  it("blocks login until privacy consent is given", () => {
    const state = {
      capabilityAvailable: true,
      privacyConsented: false,
      submitting: false,
    };

    expect(canStartWechatLogin(state)).toBe(false);
    expect(getLoginBlockedMessage(state)).toContain("隐私");
  });

  it("blocks repeated clicks while submitting", () => {
    const state = {
      capabilityAvailable: true,
      privacyConsented: true,
      submitting: true,
    };

    expect(canStartWechatLogin(state)).toBe(false);
    expect(getLoginBlockedMessage(state)).toContain("处理中");
  });

  it("allows a single request after consent", () => {
    const state = {
      capabilityAvailable: true,
      privacyConsented: true,
      submitting: false,
    };

    expect(canStartWechatLogin(state)).toBe(true);
    expect(getLoginBlockedMessage(state)).toBeNull();
  });

  it("blocks login when the platform or provider is unavailable", () => {
    const state = {
      capabilityAvailable: false,
      privacyConsented: true,
      submitting: false,
    };

    expect(canStartWechatLogin(state)).toBe(false);
    expect(getLoginBlockedMessage(state)).toContain("未启用");
  });

  it("routes a new user to the in-workbench setup flow", () => {
    expect(getPostLoginNavigation(true, false)).toEqual({
      method: "reLaunch",
      url: "/pages/building/index",
    });
  });

  it("routes an existing member to the server-backed scope selector", () => {
    expect(getPostLoginNavigation(true, true)).toEqual({
      method: "reLaunch",
      url: "/pages/onboarding/scopes/index",
    });
  });

  it("falls back to the login hint when scope discovery fails", () => {
    expect(getPostLoginNavigation(false, null)).toEqual({
      method: "reLaunch",
      url: "/pages/onboarding/scopes/index",
    });
    expect(getPostLoginNavigation(true, null)).toEqual({
      method: "reLaunch",
      url: "/pages/building/index",
    });
  });
});
