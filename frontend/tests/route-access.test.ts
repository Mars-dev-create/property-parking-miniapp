import { describe, expect, it } from "vitest";

import { decideProtectedRouteAccess } from "../src/router/access";


describe("protected route access", () => {
  it("allows an authenticated session in every environment", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "production",
        authenticated: true,
        hasActiveScope: true,
        requiresScope: true,
        developmentPreview: false,
      }),
    ).toBe("allow");
  });

  it("redirects an anonymous direct navigation", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "development",
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: false,
      }),
    ).toBe("redirect-login");
  });

  it("allows a preview only after explicit development opt-in", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "development",
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: true,
      }),
    ).toBe("allow");
  });

  it("allows an explicitly enabled staging preview after opt-in", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "staging",
        previewEnabled: true,
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: true,
      }),
    ).toBe("allow");
  });

  it("redirects a staging preview when the build flag is not enabled", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "staging",
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: true,
      }),
    ).toBe("redirect-login");
  });

  it("never allows the preview flag in production", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "production",
        previewEnabled: true,
        authenticated: false,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: true,
      }),
    ).toBe("redirect-login");
  });

  it("redirects an authenticated unbound business deep link", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "production",
        authenticated: true,
        hasActiveScope: false,
        requiresScope: true,
        developmentPreview: false,
      }),
    ).toBe("redirect-scope-selection");
  });

  it("allows an authenticated unbound onboarding page", () => {
    expect(
      decideProtectedRouteAccess({
        environment: "production",
        authenticated: true,
        hasActiveScope: false,
        requiresScope: false,
        developmentPreview: false,
      }),
    ).toBe("allow");
  });
});
