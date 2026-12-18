import { appConfig } from "@/config/env";

export class WechatCapabilityError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "WechatCapabilityError";
  }
}

export type WechatLoginCapabilityStatus =
  | "available"
  | "unsupported-platform"
  | "provider-disabled";

export type WechatLoginCapability = {
  status: WechatLoginCapabilityStatus;
  available: boolean;
  title: string;
  description: string;
};

export function resolveWechatLoginCapability(input: {
  isWechatMiniProgram: boolean;
  enabled: boolean;
}): WechatLoginCapability {
  if (!input.isWechatMiniProgram) {
    return {
      status: "unsupported-platform",
      available: false,
      title: "微信登录暂不可用",
      description: "当前环境不支持微信登录，请在微信客户端内打开。",
    };
  }
  if (!input.enabled) {
    return {
      status: "provider-disabled",
      available: false,
      title: "微信登录暂不可用",
      description: "当前环境尚未启用微信登录，请联系管理员。",
    };
  }
  return {
    status: "available",
    available: true,
    title: "微信登录已就绪",
    description: "登录后将按你的组织与小区权限进入工作台。",
  };
}

export function isWechatMiniProgramPlatform(): boolean {
  let supported = false;
  // #ifdef MP-WEIXIN
  supported = true;
  // #endif
  return supported;
}

export function isH5Platform(): boolean {
  let supported = false;
  // #ifdef H5
  supported = true;
  // #endif
  return supported;
}

export function isDevelopmentLoginAvailable(): boolean {
  return (
    import.meta.env.VITE_APP_ENV === "development" &&
    import.meta.env.VITE_DEV_LOGIN_ENABLED === "true"
  );
}

export function getWechatLoginCapability(): WechatLoginCapability {
  return resolveWechatLoginCapability({
    isWechatMiniProgram: isWechatMiniProgramPlatform(),
    enabled: appConfig.wechatLoginEnabled,
  });
}

export function requestWechatLoginCode(): Promise<string> {
  const capability = getWechatLoginCapability();
  if (!capability.available) {
    return Promise.reject(new WechatCapabilityError(capability.description));
  }
  return new Promise((resolve, reject) => {
    uni.login({
      provider: "weixin",
      success(result) {
        if (typeof result.code === "string" && result.code.length > 0) {
          resolve(result.code);
          return;
        }
        reject(new WechatCapabilityError("微信登录未返回有效临时代码"));
      },
      fail() {
        reject(new WechatCapabilityError("微信登录请求未完成，请稍后重试"));
      },
    });
  });
}
