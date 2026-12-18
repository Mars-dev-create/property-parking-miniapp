import { onPullDownRefresh } from "@dcloudio/uni-app";

/**
 * 页面下拉刷新：执行 loader 后收起原生刷新指示器。
 * 没有 finally 的话，一次失败的刷新会让指示器一直转，页面看着像卡死。
 */
export function usePullDownRefresh(loader: () => unknown): void {
  onPullDownRefresh(async () => {
    try {
      await loader();
    } finally {
      uni.stopPullDownRefresh();
    }
  });
}
