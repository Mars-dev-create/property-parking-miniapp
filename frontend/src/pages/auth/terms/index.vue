<script setup lang="ts">
import { CURRENT_SERVICE_TERMS_VERSION } from "@/auth/consent";
import LegalDocument from "@/components/base/LegalDocument.vue";
import type { LegalSection } from "@/types/legal";


const sections: readonly LegalSection[] = [
  {
    id: "service",
    title: "1. 服务范围",
    paragraphs: [
      "本产品用于物业组织内部管理楼栋、商铺、车位、费用、成员权限和统计任务。",
      "当前第一阶段的缴费为人工登记，不代表已接入微信支付或自动完成资金结算。",
    ],
  },
  {
    id: "account",
    title: "2. 账号与权限",
    paragraphs: [
      "用户应使用本人获授权账号，不能共享会话、冒用角色或尝试访问其他租户和小区数据。",
      "后端根据有效成员关系、角色权限、套餐权益和数据范围决定操作是否允许。",
    ],
  },
  {
    id: "records",
    title: "3. 业务记录",
    paragraphs: [
      "账单、缴费调整、权限变更、导出和删除等高风险操作会保留审计记录。",
      "用户应确认录入内容真实、完整，并按组织流程处理更正、撤销和争议。",
    ],
  },
  {
    id: "chat",
    title: "4. 群聊与内容规范",
    paragraphs: [
      "群聊仅用于当前租户/小区内的物业协作。用户不得发送违法、侵权、骚扰、广告或其他违反微信平台规则的内容。",
      "服务端会在发送前进行内容安全审核；不通过的消息不会投递。用户可举报违规消息，由组织按流程核查处理。",
      "违规审核记录只保存处置所需的最小信息，不保存完整消息正文。",
    ],
  },
  {
    id: "availability",
    title: "5. 服务可用性",
    paragraphs: [
      "微信审核、网络、对象存储和其他第三方服务时效不由本产品完全控制。",
      "维护或故障期间将尽力保护数据一致性并提供明确状态，但不承诺外部平台即时恢复。",
    ],
  },
];
</script>

<template>
  <LegalDocument
    title="用户服务协议"
    :version="CURRENT_SERVICE_TERMS_VERSION"
    updated-at="2026-10-25"
    intro="本协议说明物业管理助手的使用规则、责任边界和当前产品阶段。"
    :sections="sections"
  />
</template>

<style scoped lang="scss">
/* 页面无自身样式，占位规则用于让构建产出 index.wxss，保证微信开发者工具四件套齐全 */
.legal-page-host { min-width: 0; }
</style>
