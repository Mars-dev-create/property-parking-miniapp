/**
 * 操作失败统一弹窗提示。
 *
 * inline 的 AppNotice 挂在页面顶部，长表单里用户点「保存」时它常常已经滚出视野，
 * 表现成「按钮没反应」；失败原因用弹窗保证一定被看到。
 * 字段级校验仍留在表单内就地提示，不要走这里。
 */
export function showOperationError(message: string, title = "操作未完成") {
  uni.showModal({
    title,
    content: message,
    showCancel: false,
    confirmText: "知道了",
  });
}
