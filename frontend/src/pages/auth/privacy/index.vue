<script setup lang="ts">
import { CURRENT_PRIVACY_POLICY_VERSION } from "@/auth/consent";
import LegalDocument from "@/components/base/LegalDocument.vue";
import type { LegalSection } from "@/types/legal";


const sections: readonly LegalSection[] = [
  {
    id: "scope",
    title: "1. 信息处理范围",
    paragraphs: [
      "登录阶段只处理微信临时登录凭证、必要的用户标识和协议版本。临时 code 不写入日志或数据库。",
      "楼栋、房屋、联系人、车辆、账单和附件等业务信息仅在对应功能启用并获得授权后处理。",
    ],
  },
  {
    id: "purpose",
    title: "2. 使用目的",
    paragraphs: [
      "信息仅用于身份验证、物业业务协作、账单管理、安全审计和用户明确触发的通知。",
      "套餐权益不能替代角色权限和小区数据范围校验。",
    ],
  },
  {
    id: "protection",
    title: "3. 安全与保留",
    paragraphs: [
      "敏感字段按角色脱敏，密钥只保存在服务端受控配置中。日志、导出和验收凭证不记录完整隐私数据。",
      "数据按业务和法律要求保留；临时上传、导出文件和过期会话按策略清理。",
    ],
  },
  {
    id: "chat",
    title: "4. 群聊内容与内容安全",
    paragraphs: [
      "群聊消息、图片、已读状态和举报记录仅在当前租户/小区内处理。消息正文不写入应用日志、审计日志、错误上报或验收截图。",
      "发送文字和图片前，服务端会调用微信内容安全接口进行审核；审核不通过的内容不会发送或保存到聊天记录。审核服务不可用时将拒绝发送，而不是绕过审核。",
      "群聊图片通过短期签名地址访问；违规内容可被举报，由组织按流程核查处理。聊天记录按业务需要的期限保留，用户可依法申请查询、删除或限制处理。",
    ],
  },
  {
    id: "rights",
    title: "5. 用户权利",
    paragraphs: [
      "用户可以申请查询、更正、解绑或依法删除个人信息，也可以撤回非必要授权。",
      "涉及账单、支付和审计的法定留存记录可能无法立即物理删除，但会限制访问和用途。",
    ],
  },
];
</script>

<template>
  <LegalDocument
    title="隐私协议"
    :version="CURRENT_PRIVACY_POLICY_VERSION"
    updated-at="2026-10-25"
    intro="本协议说明物业管理助手在登录和物业业务中如何处理、保护和保留信息。"
    :sections="sections"
  />
</template>

<style scoped lang="scss">
/* 页面无自身样式，占位规则用于让构建产出 index.wxss，保证微信开发者工具四件套齐全 */
.legal-page-host { min-width: 0; }
</style>
