import type { VipScene } from "./types";

export interface VipBenefitItem {
  title: string;
  description: string;
  planned?: boolean;
}

export interface VipSceneContent {
  eyebrow: string;
  title: string;
  description: string;
  benefits: readonly VipBenefitItem[];
}

export const VIP_SCENE_CONTENT: Record<VipScene, VipSceneContent> = {
  shop: {
    eyebrow: "商铺管理",
    title: "解锁完整商铺资料",
    description: "免费版可查看全部商铺资料，开通后可新增、编辑、停用和归档。",
    benefits: [
      { title: "完整商铺资料管理", description: "维护商铺基础资料、经营状态和业务状态。" },
      { title: "租金收缴与欠费催收", description: "统一管理租金应收、欠费和催收记录。", planned: true },
      { title: "商铺水电费记录", description: "查看并维护商铺水电费用。", planned: true },
      { title: "商铺租金明细导出", description: "按筛选条件导出商铺租金明细。", planned: true },
      { title: "商铺缴费明细导出", description: "生成可审计的商铺缴费明细。", planned: true },
    ],
  },
  parking: {
    eyebrow: "车位系统",
    title: "解锁车位系统完整权限",
    description: "车位列表、详情、地图与五列车库保持可查看，开通后可维护车库和车位。",
    benefits: [
      { title: "车库创建与编辑", description: "维护楼层、分区、编号规则和车库状态。" },
      { title: "批量生成车位", description: "按楼层、分区和编号规则一次生成多个车位。" },
      { title: "单车位资料维护", description: "编辑位置、使用状态、费用摘要和备注。" },
      { title: "停用与归档管理", description: "保留历史数据的同时管理业务状态。" },
    ],
  },
  statistics: {
    eyebrow: "统计分析",
    title: "解锁统计 Excel 导出",
    description: "基础统计继续免费查看，开通后可创建受权限和审计保护的导出任务。",
    benefits: [
      { title: "统计 Excel 导出", description: "按统一筛选口径导出经营数据。" },
      { title: "导出权限控制", description: "结合成员角色和组织套餐校验导出资格。" },
      { title: "导出记录追踪", description: "后续正式接口将提供任务进度、过期和审计记录。", planned: true },
    ],
  },
  member: {
    eyebrow: "成员权限",
    title: "解锁成员与角色权限管理",
    description: "成员列表保持可查看，开通后可邀请成员并维护角色和权限。",
    benefits: [
      { title: "成员邀请与停用", description: "管理组织成员加入、停用和移除。", planned: true },
      { title: "角色分配", description: "为成员分配符合岗位职责的默认角色。", planned: true },
      { title: "细粒度权限管理", description: "配置成员可操作的业务模块与数据范围。", planned: true },
    ],
  },
};

export const VIP_GLOBAL_BENEFITS: readonly VipBenefitItem[] = [
  { title: "车位系统完整权限", description: "创建和维护车库、车位资料与业务状态。" },
  { title: "统计 Excel 导出", description: "按授权范围导出统计结果。" },
  { title: "商铺功能", description: "解锁商铺资料写操作与后续高级经营能力。" },
  { title: "成员权限管理", description: "管理成员邀请、角色与权限。" },
];

export function isVipScene(value: unknown): value is VipScene {
  return value === "shop" || value === "parking" || value === "statistics" || value === "member";
}
