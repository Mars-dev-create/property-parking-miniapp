export type NativeMenuButtonRect = {
  height?: number;
  top?: number;
};

export type NativeWindowMetrics = {
  statusBarHeight?: number;
};

const DEFAULT_NAVIGATION_HEIGHT_PX = 32;

function readWindowMetrics(): NativeWindowMetrics {
  try {
    const windowInfo = uni.getWindowInfo?.();
    if (typeof windowInfo?.statusBarHeight === "number") {
      return { statusBarHeight: windowInfo.statusBarHeight };
    }
  } catch {
    // 旧基础库或异常宿主没有 getWindowInfo。
  }

  try {
    const systemInfo = uni.getSystemInfoSync?.();
    if (typeof systemInfo?.statusBarHeight === "number") {
      return { statusBarHeight: systemInfo.statusBarHeight };
    }
  } catch {
    // 保持默认值，避免自定义导航页首屏抛错。
  }

  return {};
}

function readMenuButton(): NativeMenuButtonRect | null {
  try {
    const menuButton = uni.getMenuButtonBoundingClientRect?.();
    if (!menuButton) return null;
    if (typeof menuButton.height !== "number" || menuButton.height <= 0) {
      return null;
    }
    if (typeof menuButton.top !== "number") return null;
    return menuButton;
  } catch {
    return null;
  }
}

export function resolveNativeNavigationStyle(
  menuButton: NativeMenuButtonRect | null,
  windowMetrics: NativeWindowMetrics,
): Record<string, string> {
  if (
    menuButton &&
    typeof menuButton.height === "number" &&
    menuButton.height > 0 &&
    typeof menuButton.top === "number"
  ) {
    return {
      "--native-navigation-height": `${menuButton.height}px`,
      "--native-navigation-top": `${menuButton.top}px`,
    };
  }

  return {
    "--native-navigation-height": `${DEFAULT_NAVIGATION_HEIGHT_PX}px`,
    "--native-navigation-top": `${windowMetrics.statusBarHeight ?? 0}px`,
  };
}

export function getNativeNavigationStyle(): Record<string, string> {
  // #ifdef MP-WEIXIN
  return resolveNativeNavigationStyle(readMenuButton(), readWindowMetrics());
  // #endif

  return {};
}
