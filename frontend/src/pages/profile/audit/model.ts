import type { AuditLogDetail, AuditLogListItem } from "@/services/audit";

const actionLabels: Record<string, string> = {
  "building.create": "创建楼栋",
  "building.update": "编辑楼栋",
  "building.regenerate": "重新生成楼栋结构",
  "building.activate": "启用楼栋",
  "building.deactivate": "停用楼栋",
  "building.archive": "归档楼栋",
  "building.restore": "恢复楼栋",
  "building.delete": "删除楼栋",
  "room.update": "编辑户号资料",
  "person.update": "编辑人员资料",
  "room_person.bind": "绑定户号人员",
  "room_person.binding_update": "修改户号人员关系",
  "room_person.unbind": "解除户号人员关系",
  "room_vehicle.bind": "绑定户号车辆",
  "room_vehicle.unbind": "解除户号车辆",
  "property_bill.generate": "生成物业费账单",
  "property_bill.update": "编辑物业费账单",
  "property_bill.issue": "发布物业费账单",
  "property_bill.payment.record": "登记物业费缴费",
  "property_bill.payment.reverse": "冲正物业费缴费",
  "property_bill.void": "作废物业费账单",
  "utility_meter.create": "登记水电表计",
  "utility_meter.replace": "更换水电表计",
  "utility_record.create": "录入水电读数",
  "utility_record.update": "编辑水电读数",
  "utility_record.calculate": "计算水电费用",
  "utility_record.issue": "发布水电账单",
  "utility_record.correct": "更正水电读数",
  "utility_record.void": "作废水电记录",
  "group_member.update": "调整成员权限",
  "data_import.confirm": "导入基础数据",
  "file.unbind.shop_image": "移除商铺图片",
  "file.unbind.parking_asset_document": "移除车位附件",
  "building.unit.create": "新增单元",
  "building.unit.rename": "重命名单元",
  "chat.image.upload": "上传群聊图片",
  "chat.image.upload.user": "上传群聊图片",
  "chat.message.send": "发送群聊消息",
  "chat.message.send.user": "发送群聊消息",
  "community.create": "创建小区",
  "community.deactivate": "停用小区",
  "community.delete": "删除小区",
  "community.logo.update": "更换小区图标",
  "community.update": "编辑小区",
  "data_import.confirm.user": "确认导入",
  "data_import.preflight.user": "导入预检",
  "export.create": "创建导出任务",
  "group.code.accepted": "使用群组邀请码加入",
  "group.create": "创建群组",
  "group.delete": "删除群组",
  "group.invite_code.regenerate": "重新生成群组邀请码",
  "group.invite_code.revoke": "停用群组邀请码",
  "group.leave": "退出群组",
  "group.status.update": "启停群组",
  "group.transfer_owner": "移交群主",
  "group.update": "编辑群组",
  "invitation.accept": "使用邀请码加入",
  "invitation.accept.code": "使用邀请码加入",
  "invitation.create": "生成邀请码",
  "invitation.revoke": "撤销邀请码",
  "invitation.create.user": "生成邀请码",
  "invitation.revoke.user": "撤销邀请码",
  "member.permissions.update": "调整成员自定义权限",
  "member.remove": "移除成员",
  "member.update": "调整成员权限",
  "parking.reservation.cancel": "取消车位预留",
  "parking.reservation.create": "登记车位预留",
  "parking_bill.generate": "生成车位费账单",
  "parking_bill.payment.record": "登记车位费缴费",
  "parking_bill.payment.reverse": "冲正车位费缴费",
  "parking_bill.void": "作废车位费账单",
  "parking_ledger.create": "新增车库",
  "parking_ledger.delete": "删除车库",
  "parking_ledger.update": "编辑车库",
  "parking_space.update": "编辑车位",
  "parking_subject.bind": "绑定车位主体",
  "parking_subject.unbind": "解除车位主体",
  "parking_utility_meter.create": "登记车库水电表计",
  "parking_utility_record.create": "录入车库水电读数",
  "parking_vehicle.bind": "绑定车位车辆",
  "parking_vehicle.unbind": "解除车位车辆",
  "profile.avatar.update": "更换头像",
  "profile.settings.update": "更新系统设置",
  "profile.update": "编辑个人资料",
  "role.copy": "复制角色",
  "role.create": "创建角色",
  "role.deactivate": "停用角色",
  "role.update": "编辑角色",
  "property_fee_rule.create": "新增计费公式",
  "property_fee_rule.update": "修改计费公式",
  "property_fee_rule.delete": "删除计费公式",
  "room.create": "新增户号",
  "room.delete": "删除户号",
  "room.property_fee_years.update": "编辑户号物业费年份",
  "room.communication.create": "新增户号沟通记录",
  "room.communication.delete": "删除户号沟通记录",
  "property_bill.settle_arrears": "一次性结清欠费",
  "room_features.update": "编辑户号特征",
  "room_subject.bind": "绑定户号主体",
  "room_subject.binding_update": "修改户号主体关系",
  "room_subject.unbind": "解除户号主体",
  "shop.create": "新建商铺",
  "shop.delete": "删除商铺",
  "shop.update": "编辑商铺",
  "shop_bill.generate": "生成商铺费账单",
  "shop_bill.payment.record": "登记商铺费缴费",
  "shop_bill.payment.reverse": "冲正商铺费缴费",
  "shop_bill.void": "作废商铺费账单",
  "shop_subject.bind": "绑定商铺主体",
  "shop_subject.unbind": "解除商铺主体",
  "shop_subject.update": "编辑商铺主体",
  "shop_utility_meter.create": "登记商铺水电表计",
  "shop_utility_meter.replace": "更换商铺水电表计",
  "shop_utility_meter.set_kind": "设置商铺表计类型",
  "shop_utility_record.create": "录入商铺水电读数",
  "subject.update": "编辑主体资料",
  "utility_meter.batch_create": "批量登记水电表计",
  "utility_meter.set_kind": "设置表计类型",
  "utility_record.batch_create": "批量录入水电读数",
  "utility_record.payment.record": "登记水电费缴费",
  "utility_record.payment.reverse": "冲正水电费缴费",
  "workspace.initialize": "初始化工作空间",
};

const resourceLabels: Record<string, string> = {
  building: "楼栋",
  room: "户号",
  person: "人员",
  room_person_binding: "户号人员关系",
  room_vehicle_binding: "户号车辆关系",
  property_bill_batch: "物业费批次",
  property_fee_bill: "物业费账单",
  payment: "缴费流水",
  payment_proof: "缴费凭证",
  utility_meter: "水电表计",
  utility_meter_replacement: "换表记录",
  utility_record: "水电记录",
  group_member: "成员",
  chat_message: "群聊消息",
  chat_report: "群聊举报",
  data_import: "导入任务",
};

export function auditActionLabel(action: string): string {
  return actionLabels[action] ?? action;
}

export function auditResourceLabel(resourceType: string): string {
  return resourceLabels[resourceType] ?? resourceType;
}

export function auditTimeLabel(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", { hour12: false });
}

export function auditSummaryText(summary: Record<string, unknown>): string {
  const entries = Object.entries(summary);
  if (!entries.length) return "无";
  return entries
    .slice(0, 8)
    .map(([key, value]) => `${key}: ${formatValue(value)}`)
    .join("\n");
}

function formatValue(value: unknown): string {
  if (value === null) return "空";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}

export function auditFilterOptions(items: readonly AuditLogListItem[]) {
  return {
    actions: [...new Set(items.map((item) => item.action))].sort(),
    resources: [...new Set(items.map((item) => item.resource_type))].sort(),
    actors: [...new Map(items.map((item) => [item.actor_user_id, item.actor_display_name])).entries()],
  };
}

export function copyableRequestId(detail: AuditLogDetail | null): string {
  return detail?.request_id ?? "";
}
