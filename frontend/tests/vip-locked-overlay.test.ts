import { describe, expect, it } from "vitest";

import shopPage from "@/pages/shop/index.vue?raw";
import parkingLayout from "@/pages/parking/layout/index.vue?raw";
import overlay from "@/components/vip/VipLockedOverlay.vue?raw";
import subscriptionStore from "@/stores/subscription.ts?raw";
import vipAccess from "@/composables/useVipAccess.ts?raw";

describe("未开通 VIP 的蒙版虚影", () => {
  it("蒙版组件同时给出虚影层、图标和开通入口", () => {
    expect(overlay).toContain("vip-lock__ghost");
    expect(overlay).toContain('name="crown-simple"');
    expect(overlay).toContain("openBenefits");
    expect(overlay).toContain('data-testid="vip-locked-overlay"');
    // 必须高于车位选择面板（20/31）、商铺筛选/编辑层（998/999）和营业时间层（1000）
    expect(overlay).toMatch(/\.vip-lock \{[^}]*z-index: 1001/s);
    // 内容可见：半透明渐变 + H5 轻模糊，不再使用不透明底色
    expect(overlay).toContain("rgba(36, 26, 44, 0.55)");
    expect(overlay).toContain("backdrop-filter: blur(2px)");
    expect(overlay).not.toContain("linear-gradient(160deg, #241a2c 0%");
    // 顶部让开导航标题栏，Tab 页才给底部 tabBar 留空间
    expect(overlay).toContain("top: 50px");
    expect(overlay).toContain("vip-lock--with-tab-bar");
    expect(overlay).toContain("reserveTabBar");
  });

  it("提示文案按新人区分：新人给首月免费，老用户说需要开通", () => {
    expect(overlay).toContain('"新人首月免费，点击领取"');
    expect(overlay).toContain('"开通VIP后可使用"');
    expect(overlay).toMatch(/summaryLoaded\.value && vip\.isNewUser\.value/);
    // 摘要没加载完之前不下"新人"结论，避免错发首月免费
    expect(overlay).toContain("await vip.refresh()");
  });

  it("新人判定只有一处口径：订阅 store 的 isNewUser", () => {
    expect(subscriptionStore).toContain("const isNewUser = computed");
    expect(subscriptionStore).toMatch(/current\.status === "trial"/);
    expect(subscriptionStore).toMatch(/current\.status === "none" && current\.trialGrantedAt === null/);
    expect(vipAccess).toContain("isNewUser: computed(() => subscriptionStore.isNewUser)");
    // 组件里不再自己判断，避免第二套口径
    expect(overlay).not.toContain("trialGrantedAt");
  });

  it("空列表时锁定态容器仍有高度，蒙版不会被压扁", () => {
    expect(shopPage).toContain("shop-list-wrap--locked");
    expect(shopPage).toContain("min-height: 420rpx");
    // 微信 WXSS 不支持 :has
    expect(shopPage).not.toMatch(/:has\(/);
  });

  it("权益按小区缓存，切页面回来不重复请求", () => {
    expect(shopPage).toContain("entitlementTenant");
    expect(shopPage).toMatch(/if \(tenant && tenant === entitlementTenant\) return;/);
  });

  it("商铺列表未开通时保留默认内容并盖上蒙版", () => {
    expect(shopPage).toContain("shopLocked");
    expect(shopPage).toContain("VipLockedOverlay");
    expect(shopPage).toContain("shop-list--locked");
    expect(shopPage).toContain("const shopLocked = computed(() => shopEntitlement.value === false)");
    // 判定用模块权益 shop.enabled，不用 shop.write：只读用户不该被锁
    expect(shopPage).toContain("shop.enabled");
    expect(shopPage).not.toMatch(/shopLocked = computed\(\(\) => !vip\.can/);
  });

  it("车位布局和详情未开通时同样整页盖上蒙版", () => {
    expect(parkingLayout).toContain("parkingLocked");
    expect(parkingLayout).toContain("VipLockedOverlay");
    expect(parkingLayout).toContain('scene="parking"');
  });
});
