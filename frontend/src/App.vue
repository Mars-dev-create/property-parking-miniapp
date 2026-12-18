<script setup lang="ts">
import { onError, onLaunch, onUnhandledRejection } from "@dcloudio/uni-app";

import { ensureAuthenticationRestored } from "@/services/auth";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";

const sessionStore = useSessionStore();
const scopeStore = useScopeStore();
let launchedAt = 0;

/** 启动后 15 秒内的未捕获异常直接弹出来，方便真机定位白屏原因。 */
function reportRuntimeError(title: string, value: unknown) {
  if (launchedAt && Date.now() - launchedAt > 15000) return;
  const message =
    typeof value === "string"
      ? value
      : value instanceof Error
        ? `${value.name}: ${value.message}`
        : JSON.stringify(value);
  try {
    uni.setStorageSync("runtime-error-last", { title, message, at: Date.now() });
  } catch {
    // 存储失败不影响错误提示。
  }
  try {
    uni.showModal({
      title,
      content: String(message).slice(0, 300),
      showCancel: false,
    });
  } catch {
    // 弹窗失败时保留控制台错误。
  }
}

onLaunch(async () => {
  launchedAt = Date.now();
  await ensureAuthenticationRestored(sessionStore, scopeStore);
});

onError((error) => reportRuntimeError("运行异常", error));
onUnhandledRejection((options) => {
  const reason = (options as { reason?: unknown } | null)?.reason ?? options;
  reportRuntimeError("未处理异常", reason);
});
</script>

<style lang="scss">
@use "@/styles/tokens.scss" as *;
@use "@/styles/assets.scss";
@use "@/styles/pill-action.scss";

page {
  min-height: 100%;
  background: $color-background;
  color: $color-text-primary;
  font-family:
    -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Microsoft YaHei", sans-serif;
  font-size: $font-body;
  -webkit-font-smoothing: antialiased;
}

page,
uni-page-body {
  overflow-x: hidden;
}

text {
  overflow-wrap: anywhere;
}

/* #ifdef H5 */
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: 1ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 1ms !important;
  }
}
/* #endif */

view,
text,
button,
input,
textarea {
  box-sizing: border-box;
}

button,
input,
textarea {
  font: inherit;
}

page button,
uni-page-body uni-button {
  display: inline-flex;
  margin: 0;
  padding: 0;
  align-items: center;
  justify-content: center;
  line-height: 1.2;
  text-align: center;
  vertical-align: middle;
}

button::after {
  border: 0;
}

button[disabled] {
  opacity: 1;
}

/* #ifdef H5 */
button:not([disabled]) {
  cursor: pointer;
}

button:focus-visible,
input:focus-visible,
textarea:focus-visible,
[role="button"]:focus-visible {
  outline: none;
  box-shadow: $shadow-focus;
}
/* #endif */
</style>
