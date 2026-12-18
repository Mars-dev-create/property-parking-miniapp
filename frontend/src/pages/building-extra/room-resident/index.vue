<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import PageBackButton from "@/components/base/PageBackButton.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { appConfig } from "@/config/env";
import {
  CUSTOMER_NATURE_OPTIONS,
  CUSTOMER_TYPE_OPTIONS,
  LIVING_STATUS_OPTIONS,
  buildUpdateSubjectInput,
  createSubjectDraft,
  formatPhoneForDisplay,
  validateSubjectDraft,
} from "@/pages/building/model";
import {
  bindRoomSubject,
  createRoomCommunicationLog,
  deleteRoomCommunicationLog,
  getRoom,
  getSubject,
  listRoomCommunications,
  listRoomSubjects,
  updateRoom,
  updateSubject,
  type CustomerType,
  type LivingStatus,
  type RoomDetailData,
  type RoomSubjectBindingData,
  type RoomSubjectRelationType,
  type SubjectType,
} from "@/services/buildings";
import { getPreviewRoomDetail, shouldUsePreviewData } from "@/preview/demo-data";
import { useScopeStore } from "@/stores/scope";
import { useSessionStore } from "@/stores/session";
import { getNativeNavigationStyle } from "@/services/navigation-layout";
import { showOperationError } from "@/utils/feedback";

useProtectedPage();

type IdentityType = "owner" | "tenant" | "property" | "enterprise";
type PersonRole = "owner" | "tenant" | "operator" | "enterprise";
type PersonDraft = {
  localId: string;
  binding: RoomSubjectBindingData | null;
  name: string;
  phone: string;
  subjectType: SubjectType;
  organizationName: string;
  creditCode: string;
  role: PersonRole;
};
type CommunicationRecord = { time: string; operator: string; content: string };
/** 独立落库的沟通记录，带 log_id 才能单独删除。 */
type CommunicationLogItem = CommunicationRecord & { log_id: string };

const scopeStore = useScopeStore();
const sessionStore = useSessionStore();
const nativeNavigationStyle = getNativeNavigationStyle();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const loading = ref(true);
const submitting = ref(false);
const communicationSubmitting = ref(false);
const communicationLogs = ref<CommunicationLogItem[]>([]);
const errorMessage = ref("");
const identityType = ref<IdentityType>("owner");
const ownerPeople = ref<PersonDraft[]>([]);
const residentPeople = ref<PersonDraft[]>([]);
const selectedLivingStatus = ref<LivingStatus>("unknown");
const moveInDate = ref("");
const residentCount = ref("");
const selectedNature = ref(3);
const selectedType = ref<CustomerType | null>(null);
const selectedTags = ref<string[]>([]);
const customTag = ref("");
const communicationDraft = ref("");
const communicationHistory = ref<CommunicationRecord[]>([]);
const remark = ref("");

const identityOptions: Array<{ value: IdentityType; label: string }> = [
  { value: "owner", label: "业主" },
  { value: "tenant", label: "租户" },
  { value: "property", label: "物业用房" },
  { value: "enterprise", label: "企业使用" },
];
const tagOptions = ["老人家庭", "养宠家庭", "高频报修", "装修户", "独居", "有小孩", "党员"];
/** 与 room_tags 契约的 max_length 一致。 */
const MAX_ROOM_TAGS = 10;
const statusOptions = LIVING_STATUS_OPTIONS.filter((item) => item.value !== "unknown");
const natureLabels = CUSTOMER_NATURE_OPTIONS.map((item) => item.label);
const typeLabels = CUSTOMER_TYPE_OPTIONS.map((item) => item.label);
const customerTypeLabel = computed(
  () => CUSTOMER_TYPE_OPTIONS.find((item) => item.value === selectedType.value)?.label ?? "",
);

const previewMode = computed(() =>
  shouldUsePreviewData({
    developmentPreview: sessionStore.developmentPreview,
    authenticated: sessionStore.isAuthenticated,
    guestBrowseEnabled: appConfig.guestBrowseEnabled,
  }),
);
const editable = computed(() => scopeStore.hasPermission("building.write") || previewMode.value);
const identity = computed(() => {
  if (!room.value) return "";
  return `${room.value.building_name} · ${room.value.room_no || room.value.display_name}`;
});
const statusLabel = computed(
  () => LIVING_STATUS_OPTIONS.find((item) => item.value === selectedLivingStatus.value)?.label ?? "未登记",
);
const identityTag = computed(() =>
  identityType.value === "tenant"
    ? "租户"
    : identityType.value === "property"
      ? "物业用房"
      : identityType.value === "enterprise"
        ? "企业使用"
        : "待登记",
);
const permissionDenied = ref(false);
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  // 只读角色拉敏感联系方式会被 403 挡住：这是权限不足，不是加载失败，重试也不会成功。
  if (permissionDenied.value) return "no-permission" as const;
  if (errorMessage.value && !room.value) return "error" as const;
  if (!editable.value) return "no-permission" as const;
  return null;
});
const visiblePeople = computed(() => {
  if (identityType.value === "tenant") return [...residentPeople.value.filter((person) => person.role === "tenant"), ...ownerPeople.value];
  if (identityType.value === "owner") return ownerPeople.value;
  if (identityType.value === "enterprise") return ownerPeople.value.filter((person) => person.subjectType === "organization");
  return residentPeople.value.filter((person) => person.role === "operator");
});
/** 预设标签在九宫格里就地开关，自定义标签没有格子，必须单独渲染成可删除的胶囊。 */
const customTags = computed(() => selectedTags.value.filter((tag) => !tagOptions.includes(tag)));

function selectIdentity(value: IdentityType) {
  identityType.value = value;
  if (value === "tenant" && !residentPeople.value.some((person) => person.role === "tenant")) addPerson("tenant");
  if (value === "property" && !residentPeople.value.some((person) => person.role === "operator")) addPerson("operator");
  if (value === "enterprise" && !ownerPeople.value.some((person) => person.subjectType === "organization")) addPerson("enterprise");
  if ((value === "owner" || value === "tenant") && !ownerPeople.value.length) addPerson("owner");
}

/** 行里有没有需要保存的内容；空草稿行既不校验也不提交。 */
function dirtyPerson(person: PersonDraft): boolean {
  const name = person.subjectType === "individual" ? person.name.trim() : person.organizationName.trim();
  return Boolean(name || person.phone.trim() || person.creditCode.trim());
}

/** 报错时切到能看到这一行的页签，避免"报错但看不到可改字段"。 */
function revealPersonTab(person: PersonDraft) {
  if (residentPeople.value.includes(person)) {
    identityType.value = person.role === "operator" ? "property" : "tenant";
    return;
  }
  identityType.value = person.subjectType === "organization" ? "enterprise" : "owner";
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function emptyPerson(role: PersonRole): PersonDraft {
  return {
    localId: `${role}-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    binding: null,
    name: "",
    phone: "",
    subjectType: role === "enterprise" ? "organization" : "individual",
    organizationName: "",
    creditCode: "",
    role,
  };
}

function personFromBinding(binding: RoomSubjectBindingData): PersonDraft {
  const subject = binding.subject;
  const role: PersonRole =
    binding.relation_type === "tenant"
      ? "tenant"
      : binding.relation_type === "operator" || binding.relation_type === "user"
        ? "operator"
        : "owner";
  return {
    localId: binding.binding_id,
    binding,
    name: subject.individual_name ?? "",
    phone: formatPhoneForDisplay(
      subject.contacts.find((item) => item.is_primary)?.full_value
        ?? subject.contacts.find((item) => item.contact_type === "phone")?.full_value
        ?? subject.contacts[0]?.display_value
        ?? "",
    ),
    subjectType: subject.subject_type,
    organizationName: subject.organization_name ?? "",
    creditCode: subject.full_credit_code ?? "",
    role,
  };
}

function targetPeople(role: PersonRole): PersonDraft[] {
  return role === "owner" || role === "enterprise" ? ownerPeople.value : residentPeople.value;
}

function setPeople(role: PersonRole, people: PersonDraft[]) {
  if (role === "owner" || role === "enterprise") ownerPeople.value = people;
  else residentPeople.value = people;
}

function addPerson(role: PersonRole) {
  if (!editable.value || submitting.value) return;
  setPeople(role, [...targetPeople(role), emptyPerson(role)]);
}

/** 当前身份类型对应的默认新增角色。 */
function defaultPersonRole(): PersonRole {
  if (identityType.value === "property") return "operator";
  if (identityType.value === "enterprise") return "enterprise";
  if (identityType.value === "tenant") return "tenant";
  return "owner";
}

/** 新增一位住户前的二次确认：按钮曾经紧贴输入区，容易被误点。 */
function confirmAddPersonByRole(role: PersonRole): void {
  if (!editable.value || submitting.value) return;
  const label = role === "tenant" ? "租户" : role === "owner" ? "产权业主" : "住户";
  uni.showModal({
    title: `添加一位${label}`,
    content: "会新增一张空白信息卡，填写后点底部「保存」才会写入。",
    confirmText: "添加",
    confirmColor: "#ea580c",
    success: (res) => {
      if (!res.confirm) return;
      addPerson(role);
    },
  });
}

function confirmAddPerson(): void {
  confirmAddPersonByRole(defaultPersonRole());
}

function removePerson(person: PersonDraft) {
  if (!editable.value || submitting.value || person.binding) return;
  setPeople(person.role, targetPeople(person.role).filter((item) => item.localId !== person.localId));
}

function personTitle(person: PersonDraft): string {
  return person.role === "tenant"
    ? "租户"
    : person.role === "operator"
      ? "物业使用人"
      : person.role === "enterprise"
        ? "企业产权信息"
        : "产权业主";
}

function setPhone(person: PersonDraft, value: string) {
  person.phone = value.replace(/\D/g, "").slice(0, 11);
}

function toggleTag(tag: string) {
  if (!editable.value || submitting.value) return;
  if (!selectedTags.value.includes(tag) && !reserveTagSlot()) return;
  selectedTags.value = selectedTags.value.includes(tag)
    ? selectedTags.value.filter((item) => item !== tag)
    : [...selectedTags.value, tag];
}

function removeTag(tag: string) {
  selectedTags.value = selectedTags.value.filter((item) => item !== tag);
}

function addCustomTag() {
  const tag = customTag.value.trim();
  if (!tag || selectedTags.value.includes(tag)) return;
  if (!reserveTagSlot()) return;
  selectedTags.value = [...selectedTags.value, tag];
  customTag.value = "";
}

/** 契约把 room_tags 限制在 10 个；超了后端直接 422，这里先挡住并说清原因。 */
function reserveTagSlot(): boolean {
  if (selectedTags.value.length < MAX_ROOM_TAGS) return true;
  uni.showToast({ title: `标签最多 ${MAX_ROOM_TAGS} 个，请先删除再新增`, icon: "none" });
  return false;
}

function pickerNature(event: { detail?: { value?: string } }) {
  const option = CUSTOMER_NATURE_OPTIONS[Number(event.detail?.value)];
  if (option) selectedNature.value = option.value;
}

function pickerType(event: { detail?: { value?: string } }) {
  const option = CUSTOMER_TYPE_OPTIONS[Number(event.detail?.value)];
  if (option) selectedType.value = option.value;
}

/**
 * 「保存本条记录」：立即落库，不依赖底部「保存」按钮。
 * 底部「保存」只管住户资料（居住状态、标签、业主租户信息），两者互不干扰。
 */
async function saveCommunicationRecord() {
  const content = communicationDraft.value.trim();
  if (!content) {
    uni.showToast({ title: "请先填写沟通内容", icon: "none" });
    return;
  }
  if (previewMode.value) {
    // 预览模式只做本地追加，便于看清交互效果，不产生真实数据。
    // 注意：模板渲染的是 communicationLogs（带 log_id 才能单独删除），
    // 这里必须往 communicationLogs 追加，否则点了保存界面看不到变化。
    communicationLogs.value = [
      {
        log_id: `preview-${Date.now()}`,
        time: new Date().toISOString().slice(0, 10),
        operator: "演示操作员",
        content,
      },
      ...communicationLogs.value,
    ];
    communicationDraft.value = "";
    uni.showToast({ title: "本条记录已保存（演示）", icon: "success" });
    return;
  }
  if (!room.value) return;
  communicationSubmitting.value = true;
  try {
    const saved = await createRoomCommunicationLog(room.value.room_id, { content });
    communicationLogs.value = [
      {
        log_id: saved.log_id,
        time: saved.occurred_at,
        operator: saved.operator_name,
        content: saved.content,
      },
      ...communicationLogs.value,
    ];
    communicationDraft.value = "";
    uni.showToast({ title: "本条记录已保存", icon: "success" });
  } catch (error) {
    uni.showToast({ title: errorText(error, "记录保存失败"), icon: "none" });
  } finally {
    communicationSubmitting.value = false;
  }
}

/** 删除一条沟通记录：软删，历史可追溯。 */
async function removeCommunicationRecord(logId: string) {
  if (!room.value || previewMode.value) {
    communicationLogs.value = communicationLogs.value.filter((item) => item.log_id !== logId);
    return;
  }
  try {
    await deleteRoomCommunicationLog(room.value.room_id, logId);
    communicationLogs.value = communicationLogs.value.filter((item) => item.log_id !== logId);
    uni.showToast({ title: "已删除", icon: "success" });
  } catch (error) {
    uni.showToast({ title: errorText(error, "删除失败"), icon: "none" });
  }
}

async function load() {
  if (!roomId.value) {
    loading.value = false;
    errorMessage.value = "缺少户号编号，无法加载住户信息";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  permissionDenied.value = false;
  try {
    const nextRoom = previewMode.value ? getPreviewRoomDetail(roomId.value) : await getRoom(roomId.value);
    if (!nextRoom) throw new Error("演示户号不存在");
    room.value = nextRoom;
    selectedLivingStatus.value = nextRoom.living_status;
    selectedNature.value = nextRoom.customer_nature_score ?? 3;
    selectedType.value = nextRoom.customer_type ?? null;
    selectedTags.value = [...nextRoom.room_tags];
    moveInDate.value = nextRoom.move_in_date ?? "";
    residentCount.value = nextRoom.resident_count == null ? "" : String(nextRoom.resident_count);
    if (nextRoom.owner_voice) {
      communicationHistory.value = [{ time: "已有记录", operator: "物业档案", content: nextRoom.owner_voice }];
    }
    if (previewMode.value) {
      selectIdentity("owner");
      return;
    }
    // 沟通记录独立读取：读失败不影响住户资料主流程，只留空列表。
    try {
      const logs = await listRoomCommunications(roomId.value);
      communicationLogs.value = logs.items.map((item) => ({
        log_id: item.log_id,
        time: item.occurred_at,
        operator: item.operator_name,
        content: item.content,
      }));
    } catch {
      communicationLogs.value = [];
    }
    const subjects = await listRoomSubjects(roomId.value, true);
    const active = await Promise.all(
      subjects.items
        .filter((item) => item.status === "active")
        .map(async (item) => ({ ...item, subject: await getSubject(item.subject.subject_id, true) })),
    );
    ownerPeople.value = active
      .filter((item) => item.relation_type === "primary_owner" || item.relation_type === "co_owner")
      .map(personFromBinding);
    residentPeople.value = active
      .filter((item) => item.relation_type === "tenant" || item.relation_type === "operator" || item.relation_type === "user")
      .map(personFromBinding);
    remark.value = ownerPeople.value[0]?.binding?.subject.note ?? "";
    selectIdentity(
      residentPeople.value.some((person) => person.role === "tenant") ? "tenant"
        : residentPeople.value.some((person) => person.role === "operator") ? "property"
          : ownerPeople.value.some((person) => person.subjectType === "organization") ? "enterprise" : "owner",
    );
  } catch (error) {
    room.value = null;
    permissionDenied.value =
      error instanceof ApiClientError &&
      (error.statusCode === 403 || error.code === "PERMISSION_DENIED");
    errorMessage.value = errorText(error, "住户与居住详情加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

async function savePerson(person: PersonDraft, relation: RoomSubjectRelationType) {
  const draft = createSubjectDraft();
  draft.subjectType = person.subjectType;
  draft.individualName = person.name;
  draft.organizationName = person.organizationName;
  draft.creditCode = person.creditCode;
  if (person.phone.trim()) {
    const contact = draft.contacts[0];
    if (contact) contact.value = person.phone.trim();
  }
  const validated = validateSubjectDraft(draft);
  if (!validated.ok) {
    throw new Error(validated.message);
  }
  if (person.binding) {
    const update = buildUpdateSubjectInput(draft, person.binding.subject.version);
    if (!update.ok) throw new Error(update.message);
    if (person === ownerPeople.value[0]) update.value.note = remark.value.trim() || null;
    const subject = await updateSubject(person.binding.subject.subject_id, update.value);
    person.binding = { ...person.binding, subject };
    return;
  }
  if (!room.value) return;
  const binding = await bindRoomSubject(room.value.room_id, {
    subject: {
      ...validated.value,
      note: person === ownerPeople.value[0] ? remark.value.trim() || null : validated.value.note ?? null,
    },
    relation_type: relation,
    source: "manual",
  });
  person.binding = binding;
}

async function submit() {
  if (submitting.value) return;
  uni.hideKeyboard();
  if (!editable.value) {
    showOperationError("当前账号没有编辑住户信息的权限");
    return;
  }
  if (!room.value) {
    showOperationError("户号信息尚未加载完成，请稍后重试");
    return;
  }
  errorMessage.value = "";
  // 校验范围必须等于保存范围：页签外的行也会被保存，只校验当前页签会让保存中途抛错。
  for (const person of [...ownerPeople.value, ...residentPeople.value]) {
    if (!dirtyPerson(person)) continue;
    const name = person.subjectType === "individual" ? person.name.trim() : person.organizationName.trim();
    const displayPhone = formatPhoneForDisplay(person.phone);
    if (displayPhone !== person.phone) person.phone = displayPhone;
    if (!name || (displayPhone && !/^1\d{10}$/.test(displayPhone))) {
      revealPersonTab(person);
      showOperationError(person.subjectType === "individual"
        ? "请填写住户姓名，并检查手机号是否为 11 位。"
        : "请填写企业名称，并检查手机号是否为 11 位。");
      return;
    }
  }
  // 沟通记录已独立成表，底部「保存」不再提交 owner_voice，
  // 因此不能再拿历史 owner_voice 长度拦截住户资料保存（否则老数据会永久卡住）。
  const residentCountText = residentCount.value.trim();
  const residentCountValue = residentCountText === "" ? null : Number(residentCountText);
  if (
    residentCountValue !== null &&
    (!/^\d+$/.test(residentCountText) || residentCountValue > 99)
  ) {
    showOperationError("居住人数应为 0–99 的整数。");
    return;
  }
  if (moveInDate.value && !/^\d{4}-\d{2}-\d{2}$/.test(moveInDate.value)) {
    showOperationError("入住时间格式应为 YYYY-MM-DD。");
    return;
  }
  if (previewMode.value) {
    showOperationError("功能预览不保存住户资料，请登录后登记。");
    return;
  }
  submitting.value = true;
  try {
    if (!previewMode.value) {
      room.value = await updateRoom(room.value.room_id, {
        version: room.value.version,
        living_status: selectedLivingStatus.value,
        room_tags: selectedTags.value,
        customer_nature_score: selectedNature.value,
        customer_type: selectedType.value,
        move_in_date: moveInDate.value || null,
        resident_count: residentCountValue,
        // 沟通记录已独立成表并按条保存，底部「保存」不再覆盖 owner_voice。
      });
      const owners = ownerPeople.value.filter(dirtyPerson);
      for (const [index, person] of owners.entries()) {
        await savePerson(person, index === 0 ? "primary_owner" : "co_owner");
      }
      for (const person of residentPeople.value.filter(dirtyPerson)) {
        await savePerson(person, person.role === "operator" ? "user" : "tenant");
      }
    }
    uni.showToast({ title: "住户信息已保存", icon: "success", duration: 1200 });
    // 保存后回到户号详情并定位到「住户」分区：让用户看得到数据落到哪里，
    // 而不是 navigateBack 回上一页后无处可查。anchor 参数由详情页读取并滚动到对应分区。
    setTimeout(() => {
      uni.redirectTo({
        url: `/pages/building-extra/room/index?id=${roomId.value}&anchor=resident`,
        fail: () => uni.navigateBack(),
      });
    }, 800);
  } catch (error) {
    showOperationError(errorText(error, "保存失败，请稍后重试"), "保存失败");
  } finally {
    submitting.value = false;
  }
}

function goBack() {
  uni.navigateBack();
}

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  void load();
});
</script>

<template>
  <view class="resident-page" :style="nativeNavigationStyle">
    <view class="resident-header">
      <PageBackButton class="resident-header__back" @click="goBack" />
      <text class="resident-header__title">住户与居住详情</text>
    </view>
    <AppStatePanel
      v-if="pageState"
      :kind="pageState"
      :title="pageState === 'no-permission' ? '无权查看住户信息' : '正在准备住户详情'"
      :description="pageState === 'no-permission' ? '查看住户联系方式需要楼栋写权限，请联系管理员开通。' : errorMessage || '请稍候，正在读取住户与居住详情。'"
      :action-label="pageState === 'no-permission' || pageState === 'loading' ? '' : '重新加载'"
      @action="load"
    />
    <view v-else class="resident-body">
      <AppNotice v-if="errorMessage" tone="error" title="操作未完成" :description="errorMessage" />
      <view class="house-card">
        <view>
          <text class="house-card__label">房屋编号</text>
          <text class="house-card__value">{{ identity }}</text>
        </view>
        <text class="house-card__tag">{{ identityTag }}</text>
      </view>

      <view class="resident-card">
        <view class="card-title">住户身份类型</view>
        <view class="identity-options">
          <button v-for="option in identityOptions" :key="option.value" class="identity-option" :class="{ 'identity-option--active': identityType === option.value }" :disabled="!editable || submitting" @tap.stop="selectIdentity(option.value)">
            <text class="identity-option__dot">{{ identityType === option.value ? "●" : "○" }}</text>{{ option.label }}
          </button>
        </view>
      </view>

      <view class="resident-card">
        <view class="card-title-row">
          <text class="card-title">{{ identityType === "tenant" ? "租户与产权业主" : identityType === "property" ? "物业使用人信息" : identityType === "enterprise" ? "企业产权信息" : "业主信息" }}</text>
          <view class="card-title-row__actions">
            <text class="card-hint">{{ visiblePeople.length }} 条</text>
            <!-- 已有住户时，添加入口收进标题行，避免贴着输入区被误点 -->
            <text
              v-if="visiblePeople.length && editable && !submitting"
              class="resident-add-trigger"
              role="button"
              aria-label="添加住户"
              data-testid="resident-add-trigger"
              @tap.stop="confirmAddPerson"
            >＋ 添加</text>
          </view>
        </view>
        <view v-for="person in visiblePeople" :key="person.localId" class="person-card">
          <view class="person-card__heading">
            <text class="person-card__title">{{ personTitle(person) }}</text>
            <text v-if="!person.binding" class="person-card__remove" @click="removePerson(person)">移除</text>
          </view>
          <text v-if="person.role === 'owner' && identityType === 'tenant'" class="person-card__role">产权关系</text>
          <view class="subject-type-control">
            <button class="subject-type-pill" :class="{ 'subject-type-pill--active': person.subjectType === 'individual' }" :disabled="!editable || submitting || !!person.binding || identityType === 'enterprise'" @click="person.subjectType = 'individual'">自然人</button>
            <button class="subject-type-pill" :class="{ 'subject-type-pill--active': person.subjectType === 'organization' }" :disabled="!editable || submitting || !!person.binding" @click="person.subjectType = 'organization'">企业主体</button>
          </view>
          <AppFormField v-if="person.subjectType === 'individual'" v-model="person.name" label="姓名" placeholder="请输入姓名" :disabled="!editable || submitting" />
          <AppFormField v-else v-model="person.organizationName" label="企业名称" placeholder="请输入企业名称" :disabled="!editable || submitting" />
          <AppFormField v-if="person.subjectType === 'organization'" v-model="person.creditCode" label="统一社会信用代码" placeholder="请输入 18 位代码" :disabled="!editable || submitting" />
          <AppFormField :model-value="person.phone" label="手机号" placeholder="请输入手机号" input-type="number" :maxlength="11" :disabled="!editable || submitting" @update:model-value="setPhone(person, $event)" />
        </view>
        <!-- 空状态才在表单区显示大按钮，避免已有数据时误点 -->
        <view v-if="!visiblePeople.length" class="empty-person" data-testid="resident-empty-hint">
          <text class="empty-person__text">暂无登记信息</text>
          <text class="empty-person__hint">{{ editable ? "点击下方按钮添加第一位住户" : "当前户号不可编辑" }}</text>
        </view>
        <button v-if="!visiblePeople.length && editable && identityType !== 'tenant'" class="add-person" :disabled="submitting" data-testid="resident-add-empty" @tap.stop="confirmAddPerson">＋ 添加住户</button>
        <button v-else-if="!visiblePeople.length && editable" class="add-person" :disabled="submitting" data-testid="resident-add-empty" @tap.stop="confirmAddPerson">＋ 添加租户</button>
        <button v-if="!visiblePeople.length && editable && identityType === 'tenant'" class="add-person add-person--secondary" :disabled="submitting" @tap.stop="confirmAddPersonByRole('owner')">＋ 添加产权业主</button>
        <!-- 租户模式已有数据时，产权业主是次要入口，保留但弱化 -->
        <button v-if="visiblePeople.length && editable && identityType === 'tenant'" class="add-person add-person--secondary" :disabled="submitting" data-testid="resident-add-owner-secondary" @tap.stop="confirmAddPersonByRole('owner')">＋ 添加产权业主</button>
      </view>

      <view class="resident-card">
        <view class="card-title-row"><text class="card-title">居住状态</text><text class="card-hint">{{ statusLabel }}</text></view>
        <view class="status-grid">
          <button v-for="option in statusOptions" :key="option.value" class="status-option" :class="{ 'status-option--active': selectedLivingStatus === option.value }" :disabled="!editable || submitting" @tap.stop="selectedLivingStatus = option.value">{{ option.label }}</button>
        </view>
        <view class="field-row">
          <view class="picker-field field-row__item">
            <text class="field-label">入住时间</text>
            <picker mode="date" :value="moveInDate" @change="moveInDate = $event.detail.value"><view class="picker-control" :class="{ 'picker-control--empty': !moveInDate }">{{ moveInDate || "请选择入住日期" }}</view></picker>
          </view>
          <view class="picker-field field-row__item">
            <text class="field-label">居住人数</text>
            <input v-model="residentCount" class="field-input" type="number" placeholder="例如 3 人" :disabled="!editable || submitting" />
          </view>
        </view>
      </view>

      <view class="resident-card">
        <view class="card-title">客户信息</view>
        <view class="picker-field">
          <text class="field-label">客户类型</text>
          <picker mode="selector" :range="typeLabels" :value="Math.max(0, CUSTOMER_TYPE_OPTIONS.findIndex((item) => item.value === selectedType))" @change="pickerType"><view class="picker-control" :class="{ 'picker-control--empty': !customerTypeLabel }">{{ customerTypeLabel || "请选择客户类型" }}</view></picker>
        </view>
        <view class="picker-field">
          <text class="field-label">客户性质</text>
          <picker mode="selector" :range="natureLabels" :value="Math.max(0, 5 - selectedNature)" @change="pickerNature"><view class="picker-control">{{ CUSTOMER_NATURE_OPTIONS.find((item) => item.value === selectedNature)?.label || "请选择客户性质" }}</view></picker>
        </view>
        <text class="field-label">客户标签</text>
        <view class="tag-grid">
          <button v-for="tag in tagOptions" :key="tag" class="tag-option" :class="{ 'tag-option--active': selectedTags.includes(tag) }" :disabled="!editable || submitting" @tap.stop="toggleTag(tag)">{{ tag }}</button>
        </view>
        <view v-if="customTags.length" class="custom-tag-list" data-testid="resident-custom-tags">
          <view v-for="tag in customTags" :key="tag" class="custom-tag-chip">
            <text class="custom-tag-chip__text">{{ tag }}</text>
            <text class="custom-tag-chip__remove" role="button" :aria-label="`删除标签${tag}`" @click="removeTag(tag)">×</text>
          </view>
        </view>
        <view class="custom-tag-row">
          <input v-model="customTag" class="custom-tag-input" placeholder="输入自定义标签，回车新增" confirm-type="done" @confirm="addCustomTag" />
          <button class="custom-tag-button" :disabled="!editable || submitting" @tap.stop="addCustomTag">新增</button>
        </view>
      </view>

      <view class="resident-card">
        <view class="card-title-row"><text class="card-title">沟通记录</text><text class="card-hint">每条即时保存</text></view>
        <view v-if="communicationLogs.length" class="history-list">
          <view v-for="item in communicationLogs" :key="item.log_id" class="history-item">
            <view class="history-item__meta">
              <text>{{ item.time }}</text>
              <text>{{ item.operator }}</text>
              <text
                v-if="editable && !previewMode"
                class="history-item__remove"
                role="button"
                aria-label="删除这条沟通记录"
                @tap.stop="removeCommunicationRecord(item.log_id)"
              >删除</text>
            </view>
            <text class="history-item__content">{{ item.content }}</text>
          </view>
        </view>
        <view v-else class="empty-history">暂无沟通记录</view>
        <view v-if="communicationHistory.length" class="history-list">
          <view v-for="item in communicationHistory" :key="`${item.time}-${item.content}`" class="history-item">
            <view class="history-item__meta"><text>{{ item.time }}</text><text>{{ item.operator }}</text></view>
            <text class="history-item__content">{{ item.content }}</text>
          </view>
        </view>
        <view class="communication-input-row">
          <input v-model="communicationDraft" class="communication-input" placeholder="记录业主或租户提出的问题、诉求和跟进结果" />
          <button
            class="communication-button"
            :disabled="!editable || communicationSubmitting"
            @tap.stop="saveCommunicationRecord"
          >{{ communicationSubmitting ? "保存中" : "保存本条记录" }}</button>
        </view>
      </view>

      <view class="resident-card">
        <view class="card-title">备注</view>
        <textarea v-model="remark" class="remark-input" maxlength="500" placeholder="记录住户相关补充信息" />
      </view>
      <text class="privacy-note">本页面收集的个人信息仅用于物业服务联系，严格保密，不对外泄露</text>
      <view class="bottom-actions">
        <button class="bottom-button bottom-button--cancel" @tap.stop="goBack">取消</button>
        <button class="bottom-button bottom-button--save" :disabled="submitting" @tap.stop="submit">{{ submitting ? "保存中" : "保存" }}</button>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
.resident-page { min-height: 100vh; background: #f5f6f8; color: #252525; }
/* 标题栏是 border-box：96rpx 会把 48px 的安全区吃进去，标题被挤出奶油色条带。
   改成 content-box，height 只算导航条本身，安全区在它下面。 */
.resident-header { position: relative; box-sizing: content-box; display: flex; height: 96rpx; align-items: center; justify-content: center; padding-top: var(--native-navigation-top, 0rpx); background: #fff8f3; }
.resident-header__back { position: absolute; left: 8rpx; top: var(--native-navigation-top, 0rpx); bottom: 0; }
.resident-header__title { color: #1f2329; font-size: 34rpx; font-weight: 800; }
.resident-header__menu { position: absolute; right: 28rpx; bottom: 18rpx; width: 72rpx; height: 44rpx; color: #1f2329; font-size: 25rpx; line-height: 38rpx; text-align: center; background: #fff; border-radius: 24rpx; box-shadow: 0 2rpx 8rpx rgba(58, 31, 20, 0.12); }
.resident-body { display: flex; padding: 12rpx 32rpx 210rpx; flex-direction: column; gap: 18rpx; }
.resident-card, .house-card { padding: 24rpx; background: #fff; border: 2rpx solid #f0ddd3; border-radius: 18rpx; box-shadow: 0 4rpx 16rpx rgba(89, 54, 38, 0.04); }
.house-card { display: flex; align-items: center; justify-content: space-between; }
.house-card__label { display: block; color: #8e7b73; font-size: 22rpx; }
.house-card__value { display: block; margin-top: 8rpx; color: #351b16; font-size: 34rpx; font-weight: 800; }
.house-card__tag { padding: 6rpx 16rpx; color: #ea580c; font-size: 22rpx; background: #fff1e6; border-radius: 999rpx; }
.card-title-row, .person-card__heading, .field-row, .communication-input-row { display: flex; align-items: center; justify-content: space-between; gap: 14rpx; }
.card-title { color: #351b16; font-size: 28rpx; font-weight: 800; }
.card-hint, .field-label, .person-card__role { color: #8e7b73; font-size: 22rpx; }
.identity-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12rpx; margin-top: 18rpx; }
.identity-option, .status-option, .tag-option, .add-person, .custom-tag-button, .bottom-button { margin: 0; border-radius: 14rpx; }
.identity-option::after, .status-option::after, .tag-option::after, .add-person::after, .custom-tag-button::after, .bottom-button::after, .subject-type-pill::after { border: 0; }
.identity-option { min-height: 72rpx; padding: 0 14rpx; color: #5c4d47; font-size: 24rpx; background: #fff; border: 2rpx solid #ecd9ce; }
.identity-option--active { color: #ea580c; font-weight: 800; border-color: #ea580c; background: #fff8f3; }
.identity-option__dot { margin-right: 8rpx; color: #ea580c; }
.person-card { display: flex; margin-top: 16rpx; padding: 20rpx; flex-direction: column; gap: 14rpx; background: #fffaf7; border: 2rpx solid #f0ddd3; border-radius: 16rpx; }
.person-card__title { color: #351b16; font-size: 26rpx; font-weight: 800; }
.person-card__remove { color: #c2410c; font-size: 22rpx; }
.subject-type-control { display: flex; gap: 10rpx; }
.subject-type-pill { flex: 1; min-height: 62rpx; margin: 0; color: #ea580c; font-size: 23rpx; background: #fff; border: 2rpx solid #f5c9a8; border-radius: 999rpx; }
.subject-type-pill--active { color: #fff; background: #ea580c; border-color: #ea580c; }
.empty-person, .empty-history { margin-top: 16rpx; padding: 24rpx; color: #9a8b84; font-size: 23rpx; text-align: center; background: #fffaf7; border-radius: 14rpx; }
/* 空状态改成上下两行：主提示 + 引导，避免只有一句「请添加住户」 */
.empty-person { display: flex; flex-direction: column; gap: 8rpx; align-items: center; }
.empty-person__text { color: #6e625d; font-size: 25rpx; font-weight: 650; }
.empty-person__hint { color: #9a8b84; font-size: 22rpx; }
/* 已有住户时把添加入口收进标题行，命中区 88rpx */
.card-title-row__actions { display: flex; flex: 0 0 auto; gap: 16rpx; align-items: center; }
.resident-add-trigger { display: flex; min-height: 88rpx; margin: -20rpx -8rpx -20rpx 0; padding: 0 8rpx; align-items: center; justify-content: center; color: #ea580c; font-size: 23rpx; font-weight: 700; }
.add-person { width: 100%; min-height: 72rpx; margin-top: 16rpx; color: #ea580c; font-size: 24rpx; background: #fff7f1; border: 2rpx dashed #f5c9a8; }
.add-person--secondary { margin-top: 10rpx; background: #fff; border-style: solid; }
.status-grid, .tag-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10rpx; margin-top: 16rpx; }
.status-option, .tag-option { min-height: 62rpx; padding: 0 8rpx; color: #5c4d47; font-size: 21rpx; background: #fff; border: 2rpx solid #ecd9ce; }
.status-option--active, .tag-option--active { color: #fff; background: #ea580c; border-color: #ea580c; }
.field-row { align-items: flex-start; margin-top: 18rpx; }
.field-row__item { flex: 1; min-width: 0; }
.picker-field { display: flex; flex-direction: column; gap: 8rpx; }
/* 入住时间与居住人数并排，边框盒高度必须一致，否则两个控件底边对不齐。 */
.picker-control { box-sizing: border-box; height: 88rpx; padding: 0 18rpx; color: #351b16; font-size: 24rpx; line-height: 84rpx; background: #fff; border: 2rpx solid #ecd9ce; border-radius: 14rpx; }
.picker-control--empty { color: #b3a49c; }
.field-input { box-sizing: border-box; height: 88rpx; padding: 0 18rpx; color: #351b16; font-size: 24rpx; background: #fff; border: 2rpx solid #ecd9ce; border-radius: 14rpx; }
.custom-tag-list { display: flex; flex-wrap: wrap; gap: 10rpx; margin-top: 14rpx; }
.custom-tag-chip { display: flex; min-height: 60rpx; padding-left: 20rpx; align-items: center; color: #ea580c; font-size: 22rpx; background: #fff7f1; border: 2rpx solid #f5c9a8; border-radius: 999rpx; }
.custom-tag-chip__remove { display: flex; width: 56rpx; height: 60rpx; align-items: center; justify-content: center; color: #c2410c; font-size: 32rpx; line-height: 1; }
.custom-tag-row { display: flex; gap: 10rpx; margin-top: 16rpx; }
.custom-tag-input, .communication-input, .remark-input { min-width: 0; padding: 0 18rpx; color: #351b16; font-size: 24rpx; background: #fff; border: 2rpx solid #ecd9ce; border-radius: 14rpx; }
.custom-tag-input { flex: 1; height: 76rpx; }
.custom-tag-button { width: 116rpx; min-height: 76rpx; color: #ea580c; font-size: 23rpx; background: #fff7f1; border: 2rpx solid #f5c9a8; }
.history-list { display: flex; margin-top: 16rpx; flex-direction: column; gap: 10rpx; }
.history-item { padding: 16rpx; background: #fffaf7; border-left: 4rpx solid #f5c9a8; border-radius: 12rpx; }
.history-item__meta { display: flex; justify-content: space-between; gap: 12rpx; color: #9a8b84; font-size: 20rpx; }
/* 删除入口：命中区 64rpx 高，视觉保持小字不抢注意力 */
.history-item__remove { display: flex; min-width: 88rpx; min-height: 44rpx; margin: -8rpx -8rpx -8rpx auto; align-items: center; justify-content: center; color: #c0392b; font-size: 20rpx; }
.history-item__content { display: block; margin-top: 8rpx; color: #4b3932; font-size: 23rpx; line-height: 34rpx; }
.communication-input-row { align-items: stretch; margin-top: 16rpx; }
.communication-input { flex: 1; height: 78rpx; line-height: 78rpx; }
.communication-button { flex: 0 0 178rpx; min-height: 78rpx; margin: 0; padding: 0 8rpx; color: #fff; font-size: 21rpx; background: #ea580c; border: 0; border-radius: 14rpx; }
.communication-button::after { border: 0; }
.remark-input { width: 100%; min-height: 190rpx; margin-top: 16rpx; padding-top: 16rpx; line-height: 34rpx; box-sizing: border-box; }
.privacy-note { color: #a5948b; font-size: 20rpx; line-height: 30rpx; text-align: center; }
.bottom-actions { position: fixed; z-index: 10; right: 0; bottom: 0; left: 0; display: flex; justify-content: flex-end; gap: 14rpx; padding: 18rpx 32rpx calc(18rpx + env(safe-area-inset-bottom)); background: #fff; border-top: 2rpx solid #eadfd9; }
.bottom-button { min-width: 156rpx; min-height: 76rpx; font-size: 25rpx; font-weight: 800; }
.bottom-button--cancel { color: #ea580c; background: #fff; border: 2rpx solid #ea580c; }
.bottom-button--save { color: #fff; background: #ea580c; border: 2rpx solid #ea580c; }
</style>
