<script setup lang="ts">
import { onLoad, onShow, onUnload } from "@dcloudio/uni-app";
import { computed, nextTick, ref, watch } from "vue";

import { chooseSingleImage } from "@/api/files";
import AppButton from "@/components/base/AppButton.vue";
import AppFormField from "@/components/base/AppFormField.vue";
import AppIcon from "@/components/base/AppIcon.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import { resolveChatImageUrl, updateMyGroupMembership, type UpdateMyMembershipInput } from "@/services/chat";
import {
  useChatStore,
  type ChatMessageView,
  type ChatRoomStatus,
} from "@/stores/chat";
import { useSessionStore } from "@/stores/session";

useProtectedPage();

type ChatEntry =
  | { kind: "date"; key: string; label: string }
  | {
      kind: "message";
      key: string;
      message: ChatMessageView;
      mine: boolean;
      showSender: boolean;
    };

const chatStore = useChatStore();
const sessionStore = useSessionStore();

const groupId = ref("");
const groupName = ref("");
const draft = ref("");
const sending = ref(false);
const picking = ref(false);
const scrollTarget = ref("");

// 群设置：我在本群的昵称（群内可见）+ 我给这个群的备注（仅自己可见）。
// 两者都落在 group_members 上，只影响当前群，不动全局资料。
const settingsOpen = ref(false);
const settingsNickname = ref("");
const settingsRemark = ref("");
const settingsSaving = ref(false);
const settingsError = ref("");

/** 群标题优先显示我给的备注，方便在多个群之间区分。 */
const displayGroupName = computed(
  () => (roomMeta.value?.my_remark || "").trim() || groupName.value,
);

const pageStatus = computed<ChatRoomStatus>(() => {
  if (!groupId.value) return "error";
  const status = chatStore.statusFor(groupId.value);
  return status === "idle" ? "loading" : status;
});
const roomMeta = computed(() => chatStore.metaFor(groupId.value));
const errorMessage = computed(() => {
  if (!groupId.value) return "缺少群组信息，请从「我的群组」重新进入。";
  return chatStore.errorFor(groupId.value);
});
const messageList = computed(() => chatStore.messagesFor(groupId.value));
const canSend = computed(() => roomMeta.value?.can_send === true);
const isReadOnly = computed(
  () =>
    Boolean(roomMeta.value) &&
    (roomMeta.value?.read_only === true || roomMeta.value?.can_send !== true),
);
const hasMore = computed(() => chatStore.hasMoreFor(groupId.value));
const loadingOlder = computed(() => chatStore.isLoadingOlderFor(groupId.value));
const maxTextLength = computed(() => chatStore.maxTextLength);
const realtimeState = computed(() => chatStore.realtimeState);
const offline = computed(
  () => realtimeState.value === "offline" || realtimeState.value === "disabled",
);
const offlineMessage = computed(
  () =>
    chatStore.realtimeMessage ||
    "实时连接不可用，消息将定时刷新。",
);

function sanitizeDomId(value: string): string {
  const cleaned = value.replace(/[^a-zA-Z0-9_-]/g, "-");
  return cleaned.startsWith("msg-") || cleaned.startsWith("date-")
    ? cleaned
    : `msg-${cleaned}`;
}

function messageDomId(message: ChatMessageView): string {
  return sanitizeDomId(message.client_message_id || message.message_id);
}

function isMine(message: ChatMessageView): boolean {
  if (message.message_id.startsWith("local:")) return true;
  if (message.sender_user_id === "self") return true;
  return Boolean(
    sessionStore.userId && message.sender_user_id === sessionStore.userId,
  );
}

function dayKey(date: Date): string {
  return `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
}

function dateLabel(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "更早";
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(yesterday.getDate() - 1);
  const key = dayKey(at);
  if (key === dayKey(today)) return "今天";
  if (key === dayKey(yesterday)) return "昨天";
  if (at.getFullYear() === today.getFullYear()) {
    return `${at.getMonth() + 1} 月 ${at.getDate()} 日`;
  }
  return `${at.getFullYear()} 年 ${at.getMonth() + 1} 月 ${at.getDate()} 日`;
}

function timeLabel(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  return `${String(at.getHours()).padStart(2, "0")}:${String(
    at.getMinutes(),
  ).padStart(2, "0")}`;
}

const entries = computed<ChatEntry[]>(() => {
  const result: ChatEntry[] = [];
  let previousDay = "";
  let previousSender = "";
  for (const message of messageList.value) {
    const at = new Date(message.created_at);
    const key = Number.isNaN(at.getTime()) ? "unknown" : dayKey(at);
    if (key !== previousDay) {
      result.push({
        kind: "date",
        key: sanitizeDomId(`date-${key}-${result.length}`),
        label: dateLabel(message.created_at),
      });
      previousDay = key;
      previousSender = "";
    }
    const mine = isMine(message);
    result.push({
      kind: "message",
      key: messageDomId(message),
      message,
      mine,
      showSender: !mine && message.sender_user_id !== previousSender,
    });
    previousSender = message.sender_user_id;
  }
  return result;
});

const lastMessageKey = computed(() => {
  const last = messageList.value[messageList.value.length - 1];
  return last ? messageDomId(last) : "";
});

const imageUrls = computed(() =>
  messageList.value
    .filter((message) => message.message_type === "image")
    .map(imageSource)
    .filter((value) => Boolean(value)),
);

watch(lastMessageKey, async (key) => {
  if (!key) return;
  await nextTick();
  scrollTarget.value = "";
  await nextTick();
  scrollTarget.value = key;
});

function isImagePending(message: ChatMessageView): boolean {
  return (
    message.message_type === "image" &&
    message.moderation_status === "pending"
  );
}

function isImageRejected(message: ChatMessageView): boolean {
  return (
    message.message_type === "image" &&
    message.moderation_status === "rejected"
  );
}

function imageSource(message: ChatMessageView): string {
  if (message.message_type === "image" && message.moderation_status !== "approved") {
    return "";
  }
  if (message.local_image_path) return message.local_image_path;
  return resolveChatImageUrl(message.image_url);
}

function notify(message: string): void {
  uni.showToast({ title: message || "操作未完成", icon: "none" });
}

function reload(): void {
  if (!groupId.value) return;
  void chatStore.loadRoom(groupId.value);
}

/** 打开群设置：用服务端返回的当前值预填，改完只提交变化的字段。 */
function openGroupSettings(): void {
  settingsNickname.value = roomMeta.value?.my_nickname ?? "";
  settingsRemark.value = roomMeta.value?.my_remark ?? "";
  settingsError.value = "";
  settingsOpen.value = true;
}

function closeGroupSettings(): void {
  if (settingsSaving.value) return;
  settingsOpen.value = false;
  settingsError.value = "";
}

async function saveGroupSettings(): Promise<void> {
  if (!groupId.value) return;
  const nickname = settingsNickname.value.trim();
  const remark = settingsRemark.value.trim();
  if (nickname.length > 40) {
    settingsError.value = "昵称最多 40 个字";
    return;
  }
  if (remark.length > 40) {
    settingsError.value = "备注最多 40 个字";
    return;
  }
  const patch: UpdateMyMembershipInput = {};
  if (nickname !== (roomMeta.value?.my_nickname ?? "")) {
    patch.nickname = nickname || null;
  }
  if (remark !== (roomMeta.value?.my_remark ?? "")) {
    patch.remark = remark || null;
  }
  if (Object.keys(patch).length === 0) {
    settingsOpen.value = false;
    return;
  }
  settingsSaving.value = true;
  settingsError.value = "";
  try {
    await updateMyGroupMembership(groupId.value, patch);
    settingsOpen.value = false;
    notify("群设置已更新");
    // 消息里的发送者名字由服务端按最新群昵称返回，刷新一次即可同步。
    reload();
  } catch (error) {
    settingsError.value = error instanceof Error ? error.message : "群设置保存失败";
  } finally {
    settingsSaving.value = false;
  }
}

function leaveRoom(): void {
  uni.navigateBack();
}

async function send(): Promise<void> {
  const text = draft.value.trim();
  if (!text || !canSend.value || sending.value) return;
  draft.value = "";
  sending.value = true;
  try {
    const ok = await chatStore.sendText(groupId.value, text);
    if (!ok) notify(chatStore.actionError);
  } finally {
    sending.value = false;
  }
}

async function pickImage(): Promise<void> {
  if (!canSend.value || picking.value) return;
  picking.value = true;
  try {
    const selected = await chooseSingleImage(
      "未读取到所选图片",
      "选择图片失败",
    );
    if (!selected) return;
    const ok = await chatStore.sendImage(
      groupId.value,
      selected.filePath,
      selected.sizeBytes,
    );
    if (!ok) notify(chatStore.actionError);
  } catch (error) {
    notify(error instanceof Error ? error.message : "选择图片失败");
  } finally {
    picking.value = false;
  }
}

async function retry(message: ChatMessageView): Promise<void> {
  if (message.local_state !== "failed") return;
  const ok = await chatStore.retrySend(
    groupId.value,
    message.client_message_id,
  );
  if (!ok) notify(chatStore.actionError || "重试失败，请稍后再试");
}

function previewImage(message: ChatMessageView): void {
  if (message.moderation_status !== "approved") return;
  const current = imageSource(message);
  if (!current) return;
  const urls = imageUrls.value.length ? imageUrls.value : [current];
  uni.previewImage({ urls, current });
}

function loadOlder(): void {
  void chatStore.loadOlder(groupId.value);
}

function copyMessage(message: ChatMessageView): void {
  const value =
    message.message_type === "text"
      ? message.text ?? ""
      : imageSource(message);
  if (!value) {
    notify("没有可复制的内容");
    return;
  }
  void uni
    .setClipboardData({ data: value })
    .then(() => notify("已复制"))
    .catch(() => notify("复制失败，请手动选择文本"));
}

async function reportMessage(message: ChatMessageView): Promise<void> {
  if (message.message_id.startsWith("local:")) {
    notify("消息发送成功后才能举报");
    return;
  }
  const modal = await uni.showModal({
    title: "举报消息",
    editable: true,
    placeholderText: "请填写举报原因（最多 200 字）",
    confirmText: "提交举报",
  });
  if (!modal.confirm) return;
  const reason = (modal.content ?? "").trim();
  if (!reason) {
    notify("请填写举报原因");
    return;
  }
  const ok = await chatStore.reportMessage(
    groupId.value,
    message.message_id,
    reason,
  );
  notify(ok ? "举报已提交" : chatStore.actionError);
}

function openMessageActions(message: ChatMessageView): void {
  const actions: string[] = [];
  const canCopy =
    message.message_type === "text"
      ? Boolean(message.text)
      : Boolean(
          message.moderation_status === "approved" && imageSource(message),
        );
  if (canCopy) {
    actions.push(message.message_type === "text" ? "复制" : "复制图片链接");
  }
  if (!isMine(message) && !message.message_id.startsWith("local:")) {
    actions.push("举报");
  }
  if (!actions.length) return;
  uni.showActionSheet({
    itemList: actions,
    success(result) {
      const action = actions[result.tapIndex];
      if (!action) return;
      if (action === "举报") {
        void reportMessage(message);
        return;
      }
      copyMessage(message);
    },
  });
}

function handleReconnect(): void {
  chatStore.reconnectRealtime();
}

onLoad((options) => {
  const query = (options ?? {}) as Record<string, string | undefined>;
  groupId.value = query.group_id ?? "";
  groupName.value = query.group_name ?? "";
  if (groupName.value) {
    uni.setNavigationBarTitle({ title: groupName.value });
  }
  if (groupId.value) void chatStore.openRoom(groupId.value);
});

// 群备注只有自己可见，加载到群信息后用它覆盖标题，方便区分同名群。
watch(displayGroupName, (title) => {
  if (title) uni.setNavigationBarTitle({ title });
});

onShow(() => {
  if (groupId.value) void chatStore.backfill(groupId.value);
});

onUnload(() => {
  if (groupId.value) chatStore.closeRoom(groupId.value);
});

watch(
  () => roomMeta.value?.group_name,
  (name) => {
    if (name) uni.setNavigationBarTitle({ title: name });
  },
);
</script>

<template>
  <view class="chat-page" data-testid="chat-page">
    <view
      v-if="pageStatus !== 'ready' && pageStatus !== 'empty'"
      class="chat-state"
    >
      <AppStatePanel
        v-if="pageStatus === 'loading'"
        kind="loading"
        title="正在加载群聊"
        description="正在获取消息和成员信息。"
        data-testid="chat-loading"
      />
      <AppStatePanel
        v-else-if="pageStatus === 'no-permission'"
        kind="no-permission"
        title="无法访问这个群聊"
        :description="
          errorMessage ||
          '你已不在该群组，或群组已归档。请联系管理员重新加入。'
        "
        action-label="返回"
        data-testid="chat-no-permission"
        @action="leaveRoom"
      />
      <AppStatePanel
        v-else
        kind="error"
        title="群聊加载失败"
        :description="errorMessage"
        action-label="重新加载"
        data-testid="chat-error"
        @action="reload"
      />
    </view>

    <view v-else class="chat-shell">
      <view class="chat-header">
        <text class="chat-header__meta">
          {{ roomMeta?.member_count ?? 0 }} 位成员
        </text>
        <view class="chat-header__actions">
          <text v-if="isReadOnly" class="chat-header__badge">只读</text>
          <text
            class="chat-header__settings"
            role="button"
            aria-label="群设置"
            data-testid="chat-settings-entry"
            @click="openGroupSettings"
          >群设置</text>
        </view>
      </view>

      <AppNotice
        v-if="isReadOnly"
        class="chat-banner"
        tone="warning"
        title="群组已停用"
        description="当前只能查看历史消息，不能发送新消息。"
        data-testid="chat-readonly"
      />
      <view
        v-if="offline"
        class="chat-offline"
        data-testid="chat-offline-banner"
        role="alert"
      >
        <AppIcon name="warning-circle" tone="primary" :size="18" decorative />
        <text class="chat-offline__text">{{ offlineMessage }}</text>
        <text
          class="chat-offline__action"
          role="button"
          data-testid="chat-reconnect"
          @click="handleReconnect"
        >重试</text>
      </view>

      <scroll-view
        class="chat-scroll"
        scroll-y
        :scroll-into-view="scrollTarget"
        :scroll-with-animation="true"
        :show-scrollbar="false"
      >
        <view class="chat-list" data-testid="chat-list">
          <view v-if="hasMore" class="chat-load-older">
            <text
              class="chat-load-older__button"
              role="button"
              data-testid="chat-load-older"
              @click="loadOlder"
            >{{ loadingOlder ? "正在加载…" : "加载更早消息" }}</text>
          </view>
          <text v-else-if="messageList.length" class="chat-load-older__end">
            没有更早的消息了
          </text>

          <template v-for="entry in entries" :key="entry.key">
            <text v-if="entry.kind === 'date'" :id="entry.key" class="chat-date">
              {{ entry.label }}
            </text>
            <view
              v-else
              :id="entry.key"
              class="chat-message"
              :class="{ 'chat-message--mine': entry.mine }"
            >
              <view
                class="chat-message__body"
                :class="{ 'chat-message__body--mine': entry.mine }"
              >
                <text v-if="entry.showSender" class="chat-message__sender">
                  {{ entry.message.sender_name }}
                </text>
                <view
                  v-if="entry.message.message_type === 'text'"
                  class="chat-bubble chat-bubble--text"
                  @longpress="openMessageActions(entry.message)"
                >
                  <text class="chat-bubble__text">{{ entry.message.text }}</text>
                </view>
                <view
                  v-else
                  class="chat-bubble chat-bubble--image"
                  @longpress="openMessageActions(entry.message)"
                >
                  <view
                    v-if="isImagePending(entry.message)"
                    class="chat-bubble__image-status chat-bubble__image-status--pending"
                    data-testid="chat-image-pending"
                  >
                    <AppIcon name="hourglass" tone="primary" :size="24" decorative />
                    <text>审核中</text>
                  </view>
                  <view
                    v-else-if="isImageRejected(entry.message)"
                    class="chat-bubble__image-status chat-bubble__image-status--rejected"
                    data-testid="chat-image-rejected"
                  >
                    <AppIcon name="x-circle" tone="danger" :size="24" decorative />
                    <text>未通过审核</text>
                  </view>
                  <image
                    v-else-if="imageSource(entry.message)"
                    class="chat-bubble__image"
                    :src="imageSource(entry.message)"
                    mode="widthFix"
                    @click="previewImage(entry.message)"
                  />
                  <view v-else class="chat-bubble__image-fallback">
                    <AppIcon name="warning-circle" tone="muted" :size="24" decorative />
                    <text>图片加载失败</text>
                  </view>
                </view>
                <view class="chat-message__meta">
                  <text class="chat-message__time">
                    {{ timeLabel(entry.message.created_at) }}
                  </text>
                  <text
                    v-if="entry.message.local_state === 'sending'"
                    class="chat-message__state"
                  >发送中…</text>
                  <text
                    v-else-if="entry.message.local_state === 'failed'"
                    class="chat-message__state chat-message__state--failed"
                    role="button"
                    data-testid="chat-retry"
                    @click="retry(entry.message)"
                  >发送失败，点击重试</text>
                </view>
              </view>
              <button
                class="chat-message__more"
                :aria-label="`${entry.message.sender_name}的消息操作`"
                @click="openMessageActions(entry.message)"
              >
                <AppIcon name="more" tone="muted" :size="18" decorative />
              </button>
            </view>
          </template>

          <view v-if="!messageList.length" class="chat-empty">
            <AppStatePanel
              kind="empty"
              title="还没有消息"
              :description="
                canSend
                  ? '发一条消息，和群组成员开始协作。'
                  : '这里还没有历史消息。'
              "
              :hide-icon="true"
            />
          </view>
        </view>
      </scroll-view>

      <view v-if="isReadOnly" class="chat-composer chat-composer--disabled">
        <text class="chat-composer__readonly">群组已停用，暂不能发送消息。</text>
      </view>
      <view
        v-else
        class="chat-composer"
        data-testid="chat-composer"
      >
        <button
          class="chat-composer__image"
          :disabled="!canSend || picking"
          aria-label="选择图片"
          data-testid="chat-pick-image"
          @click="pickImage"
        >
          <AppIcon name="plus" tone="primary" :size="24" decorative />
        </button>
        <textarea
          v-model="draft"
          class="chat-composer__input"
          :maxlength="maxTextLength"
          :disabled="!canSend"
          placeholder="输入消息…"
          auto-height
          confirm-type="send"
          :cursor-spacing="20"
          @confirm="send"
        />
        <AppButton
          class="chat-composer__send"
          :block="false"
          :disabled="!canSend || !draft.trim()"
          :loading="sending"
          data-testid="chat-send"
          @click="send"
        >发送</AppButton>
      </view>
    </view>

    <!-- 群设置弹层：昵称群内可见，备注只有自己可见；都只影响当前群 -->
    <view
      v-if="settingsOpen"
      class="group-settings"
      role="dialog"
      aria-modal="true"
      aria-label="群设置"
      data-testid="chat-settings-sheet"
    >
      <view class="group-settings__backdrop" @click="closeGroupSettings" />
      <view class="group-settings__panel">
        <view class="group-settings__header">
          <text class="group-settings__title">群设置</text>
          <text
            class="group-settings__close"
            role="button"
            aria-label="关闭群设置"
            @click="closeGroupSettings"
          >×</text>
        </view>
        <scroll-view scroll-y class="group-settings__body" :show-scrollbar="false">
          <AppFormField
            v-model="settingsNickname"
            test-id="chat-settings-nickname"
            label="我在本群的昵称"
            placeholder="留空则显示你的个人昵称"
            :maxlength="40"
            :disabled="settingsSaving"
          />
          <text class="group-settings__hint">只有这个群显示，换别的群不受影响。</text>
          <AppFormField
            v-model="settingsRemark"
            test-id="chat-settings-remark"
            label="我对本群的备注"
            placeholder="留空则显示群名称"
            :maxlength="40"
            :disabled="settingsSaving"
          />
          <text class="group-settings__hint">只有你自己能看到，用来在群列表里区分同名群。</text>
          <AppNotice
            v-if="settingsError"
            tone="error"
            title="保存未完成"
            :description="settingsError"
          />
        </scroll-view>
        <view class="group-settings__footer">
          <AppButton
            variant="secondary"
            :block="false"
            :disabled="settingsSaving"
            @click="closeGroupSettings"
          >取消</AppButton>
          <AppButton
            :block="false"
            :loading="settingsSaving"
            :disabled="settingsSaving"
            data-testid="chat-settings-save"
            @click="saveGroupSettings"
          >保存</AppButton>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.chat-page {
  display: flex;
  height: 100vh;
  height: 100dvh;
  flex-direction: column;
  overflow: hidden;
  background: $color-background;
}

.chat-state {
  padding: $spacing-3 $spacing-2;
}

.chat-shell {
  display: flex;
  width: 100%;
  max-width: $page-max-width;
  margin: 0 auto;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.chat-header {
  display: flex;
  padding: $spacing-1-5 $spacing-2;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1-5;
  background: $color-surface;
  border-bottom: 2rpx solid $color-border-subtle;
}

.chat-header__meta {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 32rpx;
}

.chat-header__badge {
  padding: 4rpx 16rpx;
  flex: 0 0 auto;
  color: $color-warning;
  font-size: $font-caption;
  font-weight: 700;
  background: $color-warning-soft;
  border-radius: $radius-pill;
}

.chat-header__actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-1;
}

/* 命中区 88rpx，视觉字号保持 caption 级 */
.chat-header__settings {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  margin: -24rpx 0;
  padding: 0 8rpx;
  align-items: center;
  justify-content: center;
  color: $color-primary;
  font-size: $font-caption;
  font-weight: 700;
}

/* 改昵称弹层 */
.group-settings {
  position: fixed;
  z-index: 1000;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
}

.group-settings__backdrop {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  background: rgba(20, 33, 61, 0.36);
}

.group-settings__panel {
  position: relative;
  z-index: 1;
  display: flex;
  width: 100%;
  max-height: 78vh;
  flex: 0 0 auto;
  flex-direction: column;
  overflow: hidden;
  background: $color-surface;
  border-radius: 32rpx 32rpx 0 0;
  box-shadow: 0 -16rpx 64rpx rgba(20, 33, 61, 0.2);
}

.group-settings__header {
  display: flex;
  padding: 28rpx $spacing-2 20rpx;
  align-items: center;
  justify-content: space-between;
  gap: $spacing-1;
  border-bottom: 2rpx solid $color-border-subtle;
}

.group-settings__title {
  color: $color-text-primary;
  font-size: $font-title;
  font-weight: 800;
}

.group-settings__close {
  display: flex;
  min-width: 88rpx;
  min-height: 88rpx;
  margin: -20rpx -20rpx -20rpx 0;
  align-items: center;
  justify-content: center;
  color: $color-text-muted;
  font-size: 44rpx;
  line-height: 1;
}

.group-settings__body {
  min-height: 0;
  flex: 1 1 auto;
  overflow-y: auto;
  padding: $spacing-2;
}

.group-settings__hint {
  display: block;
  margin-top: $spacing-1;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 1.6;
}

.group-settings__footer {
  display: flex;
  padding: 20rpx $spacing-2 calc(24rpx + constant(safe-area-inset-bottom));
  padding: 20rpx $spacing-2 calc(24rpx + env(safe-area-inset-bottom));
  gap: $spacing-1;
  border-top: 2rpx solid $color-border-subtle;
}

.chat-banner {
  margin: $spacing-1-5 $spacing-2 0;
  flex: 0 0 auto;
}

.chat-offline {
  display: flex;
  margin: $spacing-1-5 $spacing-2 0;
  padding: $spacing-1 $spacing-1-5;
  flex: 0 0 auto;
  align-items: center;
  gap: $spacing-1;
  background: $color-warning-soft;
  border: 2rpx solid $color-warning;
  border-radius: $radius-control;
}

.chat-offline__text {
  min-width: 0;
  flex: 1;
  color: $color-warning;
  font-size: $font-caption;
  line-height: 34rpx;
}

.chat-offline__action {
  padding: 4rpx 8rpx;
  flex: 0 0 auto;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 800;
}

.chat-scroll {
  height: 0;
  flex: 1 1 0;
}

.chat-list {
  display: flex;
  padding: $spacing-1-5 $spacing-2 $spacing-3;
  flex-direction: column;
  gap: $spacing-1-5;
}

.chat-load-older {
  display: flex;
  justify-content: center;
}

.chat-load-older__button {
  padding: $spacing-1 $spacing-2;
  color: $color-primary-text;
  font-size: $font-caption;
  font-weight: 700;
}

.chat-load-older__end {
  display: block;
  color: $color-text-muted;
  font-size: $font-caption;
  text-align: center;
}

.chat-date {
  align-self: center;
  padding: 4rpx 18rpx;
  color: $color-text-muted;
  font-size: $font-caption;
  background: $color-tag-neutral;
  border-radius: $radius-pill;
}

.chat-message {
  display: flex;
  align-items: flex-start;
  gap: $spacing-1;
}

.chat-message--mine {
  flex-direction: row-reverse;
}

.chat-message__body {
  display: flex;
  max-width: 78%;
  flex-direction: column;
  align-items: flex-start;
  gap: 4rpx;
}

.chat-message__body--mine {
  align-items: flex-end;
}

.chat-message__sender {
  padding-left: $spacing-half;
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 30rpx;
}

.chat-bubble {
  max-width: 100%;
  padding: $spacing-1 $spacing-1-5;
  background: $color-surface;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-lg;
}

.chat-bubble--image {
  padding: 8rpx;
}

.chat-bubble--text {
  word-break: break-word;
}

.chat-bubble__text {
  color: $color-text-primary;
  font-size: $font-body;
  line-height: 42rpx;
  white-space: pre-wrap;
}

.chat-message--mine .chat-bubble {
  color: $color-text-inverse;
  background: $color-primary;
  border-color: $color-primary;
}

.chat-message--mine .chat-bubble__text {
  color: $color-text-inverse;
}

.chat-bubble__image {
  display: block;
  width: 320rpx;
  max-width: 100%;
  border-radius: $radius-md;
}

.chat-bubble__image-fallback {
  display: flex;
  width: 240rpx;
  height: 160rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  color: $color-text-muted;
  font-size: $font-caption;
  background: $color-surface-subtle;
  border-radius: $radius-md;
}

.chat-bubble__image-status {
  display: flex;
  width: 240rpx;
  height: 160rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: $spacing-half;
  font-size: $font-caption;
  border-radius: $radius-md;
}

.chat-bubble__image-status--pending {
  color: $color-warning;
  background: $color-warning-soft;
}

.chat-bubble__image-status--rejected {
  color: $color-error;
  font-weight: 700;
  background: $color-error-soft;
}

.chat-message--mine .chat-bubble__image-status--pending {
  color: $color-warning;
  background: $color-warning-soft;
}

.chat-message--mine .chat-bubble__image-status--rejected {
  color: $color-error;
  background: $color-error-soft;
}

.chat-message__meta {
  display: flex;
  padding: 0 $spacing-half;
  align-items: center;
  gap: $spacing-half;
}

.chat-message__time {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 30rpx;
}

.chat-message__state {
  color: $color-text-muted;
  font-size: $font-caption;
  line-height: 30rpx;
}

.chat-message__state--failed {
  color: $color-error;
  font-weight: 700;
}

.chat-message__more {
  display: flex;
  width: $touch-min;
  height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 0;
  opacity: 0.6;
}

.chat-message__more::after {
  border: 0;
}

.chat-empty {
  margin-top: $spacing-2;
}

.chat-composer {
  display: flex;
  padding: $spacing-1-5 $spacing-2;
  padding-bottom: calc(#{$spacing-1-5} + constant(safe-area-inset-bottom));
  padding-bottom: calc(#{$spacing-1-5} + env(safe-area-inset-bottom));
  flex: 0 0 auto;
  align-items: flex-end;
  gap: $spacing-1;
  background: $color-surface;
  border-top: 2rpx solid $color-border-subtle;
}

.chat-composer__image {
  display: flex;
  width: $touch-min;
  min-width: $touch-min;
  height: $touch-min;
  min-height: $touch-min;
  margin: 0;
  padding: 0;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  background: $color-primary-soft;
  border: 0;
  border-radius: $radius-md;
}

.chat-composer__image::after {
  border: 0;
}

.chat-composer__input {
  min-height: 72rpx;
  max-height: 180rpx;
  padding: $spacing-1 $spacing-1-5;
  flex: 1;
  color: $color-text-primary;
  font-size: $font-body;
  line-height: 40rpx;
  background: $color-surface-subtle;
  border: 2rpx solid $color-border-subtle;
  border-radius: $radius-lg;
}

.chat-composer__send {
  flex: 0 0 auto;
  min-width: 128rpx;
  height: $touch-min;
  min-height: $touch-min;
}

.chat-composer--disabled {
  justify-content: center;
}

.chat-composer__readonly {
  color: $color-text-muted;
  font-size: $font-small;
  line-height: 40rpx;
}

@media (max-width: 360px) {
  .chat-message__body {
    max-width: 84%;
  }

  .chat-bubble__image {
    width: 260rpx;
  }
}
</style>
