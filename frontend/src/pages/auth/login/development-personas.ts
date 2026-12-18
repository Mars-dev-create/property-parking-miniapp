/** 开发身份只允许出现在开发构建；生产包必须整体摇掉这段数据与面板文案。 */
const developmentEntryEnabled =
  import.meta.env.VITE_APP_ENV === "development" &&
  import.meta.env.VITE_DEV_LOGIN_ENABLED === "true";

const developmentPersonaRows = [
  {
    value: "owner_pro",
    label: "负责人（专业版）",
    scope: "两个演示小区",
    description: "验收全部功能、高风险操作、套餐和权限配置。",
  },
  {
    value: "general_manager",
    label: "总经理（专业版）",
    scope: "两个演示小区",
    description: "验收经营统计和专业模块管理。",
  },
  {
    value: "manager_a",
    label: "小区经理",
    scope: "锦云府",
    description: "验收楼栋、商铺和车位的日常管理。",
  },
  {
    value: "clerk_building_1",
    label: "楼栋文员",
    scope: "锦云府 1号楼",
    description: "验收按楼栋隔离的数据范围。",
  },
  {
    value: "accountant_a",
    label: "会计",
    scope: "锦云府",
    description: "验收费用、统计和导出。",
  },
  {
    value: "security_a",
    label: "保洁/保安",
    scope: "锦云府",
    description: "验收只读权限和敏感信息脱敏。",
  },
  {
    value: "utility_worker_1",
    label: "水电工",
    scope: "锦云府 1号楼",
    description: "验收水电录入和越权拒绝。",
  },
  {
    value: "resident_101",
    label: "101 室业主",
    scope: "仅本人资产",
    description: "验收业主视图和隐私隔离。",
  },
  {
    value: "owner_basic",
    label: "负责人（基础版）",
    scope: "基础版演示小区",
    description: "验收专业功能和导出权益拒绝。",
  },
  {
    value: "suspended_member",
    label: "已停用成员",
    scope: "无可用范围",
    description: "验收停用账号不能创建会话。",
  },
  {
    value: "new_owner",
    label: "新负责人（未初始化）",
    scope: "尚未创建物业",
    description: "验收首次创建物业、首个小区和负责人工作空间。",
  },
  {
    value: "new_member",
    label: "新成员（待邀请）",
    scope: "尚未加入团队",
    description: "验收邀请码加入、角色调整和会话失效。",
  },
  {
    value: "new_team_member",
    label: "班组成员（待邀请）",
    scope: "尚未加入团队",
    description: "验收群组邀请、TEAM_SET 资产范围和会话失效。",
  },
] as const;

export type DevelopmentPersonaRow = (typeof developmentPersonaRows)[number];
export type DevelopmentPersonaCode = DevelopmentPersonaRow["value"];

/** 运行时按开关取清单；生产构建里为空且整段数据被摇掉。 */
export function developmentPersonaList(): readonly DevelopmentPersonaRow[] {
  return developmentEntryEnabled ? developmentPersonaRows : [];
}

export const developmentPersonas: readonly DevelopmentPersonaRow[] = developmentPersonaList();

export function getDevelopmentPersona(code: string) {
  return developmentPersonas.find((persona) => persona.value === code);
}

/** 面板文案同样只允许出现在开发构建：生产包里由 Rollup 摇成空对象。 */
export const developmentPanelCopy = developmentEntryEnabled
  ? {
      noticeTitle: "本地开发会话",
      noticeDescription: "选择预置身份后，系统将调用真实接口并创建正式会话。",
      selectLabel: "验收身份",
      selectHelp: "身份只决定确定性演示数据，不能填写任意角色或权限。",
      scopeLabel: "数据范围",
      actionLabel: "以该身份登录",
      submittingLabel: "登录中…",
    }
  : {
      noticeTitle: "",
      noticeDescription: "",
      selectLabel: "",
      selectHelp: "",
      scopeLabel: "",
      actionLabel: "",
      submittingLabel: "",
    };
