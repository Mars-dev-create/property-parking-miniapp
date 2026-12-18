import type { AppIconName as CurrentAppIconName, AppIconTone as CurrentAppIconTone } from "./icon";
import { resolveIconSource } from "./icon";

export type AppIconName = CurrentAppIconName;
export type AppIconSize = "xs" | "sm" | "md" | "lg" | "xl" | "2xl";
export type AppIconTone = CurrentAppIconTone | "secondary" | "tertiary" | "inverse";

export const APP_ICON_SIZES: Record<AppIconSize, string> = {
  xs: "24rpx",
  sm: "30rpx",
  md: "36rpx",
  lg: "40rpx",
  xl: "48rpx",
  "2xl": "60rpx",
};

export const APP_ICON_COLORS: Record<AppIconTone, string> = {
  primary: "#2563eb",
  secondary: "#5b616b",
  tertiary: "#9499a0",
  muted: "#9ca3af",
  danger: "#dc2626",
  inverse: "#ffffff",
  navy: "#172033",
  success: "#0f9f6e",
  warning: "#ff8c00",
  white: "#ffffff",
};

export const APP_ICON_TYPES: Record<AppIconName, string> = Object.fromEntries(
  [] as Array<[AppIconName, string]>,
) as Record<AppIconName, string>;

export { resolveIconSource };
