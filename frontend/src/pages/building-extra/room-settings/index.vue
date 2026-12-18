<script setup lang="ts">
import { onLoad } from "@dcloudio/uni-app";
import { computed, reactive, ref } from "vue";

import { ApiClientError } from "@/api/response";
import AppFormField from "@/components/base/AppFormField.vue";
import AppNotice from "@/components/base/AppNotice.vue";
import AppStatePanel from "@/components/base/AppStatePanel.vue";
import { useProtectedPage } from "@/composables/useProtectedPage";
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import {
  createRoomDraft,
  LIVING_STATUS_GROUPS,
  livingStatusColor,
  pickMarkToggleTargets,
  ROOM_MARK_CODES,
  roomFeatureCodeToMark,
  roomMarkColor,
  roomMarkLabel,
  roomSheetIdentity,
  validateRoomDraft,
  type RoomDraft,
  type RoomMarkCode,
} from "@/pages/building/model";
import {
  getRoom,
  listRoomFeatures,
  updateRoom,
  updateRoomFeatures,
  type LivingStatus,
  type RoomDetailData,
  type RoomFeatureItemData,
  type UpdateRoomFeatureItemInput,
} from "@/services/buildings";
import { useScopeStore } from "@/stores/scope";

useProtectedPage();

const scopeStore = useScopeStore();
const roomId = ref("");
const room = ref<RoomDetailData | null>(null);
const serverFeatures = ref<RoomFeatureItemData[]>([]);
const quickFeatures = ref<RoomFeatureItemData[]>([]);
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
const validationMessage = ref("");
const ownerVoice = ref("");
const draft = reactive<RoomDraft>({
  roomNo: "",
  displayName: "",
  areaSqm: "",
  livingStatus: "unknown",
  roomTags: "",
  usagePurpose: "unknown",
});
type SettingsBaseline = {
  livingStatus: LivingStatus;
  roomTags: string[];
  ownerVoice: string;
  version: number;
};
const baseline = ref<SettingsBaseline | null>(null);

const editable = computed(() => scopeStore.hasPermission("building.write"));
const identity = computed(() => {
  const next = roomSheetIdentity(room.value);
  return next.roomNo ? `${next.buildingName} · ${next.roomNo}` : next.buildingName;
});
const pageState = computed(() => {
  if (loading.value) return "loading" as const;
  if (errorMessage.value && !room.value) return "error" as const;
  if (!editable.value) return "no-permission" as const;
  return null;
});
const markItems = computed(() =>
  ROOM_MARK_CODES.map((code) => {
    const selected = quickFeatures.value.some(
      (entry) => entry.presence === "present" && roomFeatureCodeToMark(entry.code) === code,
    );
    return {
      code,
      presence: selected ? ("present" as const) : ("unregistered" as const),
      label: roomMarkLabel(code),
      color: roomMarkColor(code),
    };
  }),
);

type SelectedMarkNote = {
  markCode: RoomMarkCode;
  featureCode: RoomFeatureItemData["code"];
  label: string;
  color: string;
  note: string;
  hasNote: boolean;
  version: number;
  quantity: number | null;
  flagValue: boolean | null;
};

type NoteEditorState = {
  markCode: RoomMarkCode;
  featureCode: RoomFeatureItemData["code"];
  label: string;
  color: string;
  version: number;
  quantity: number | null;
  flagValue: boolean | null;
  text: string;
};

const selectedMarkNotes = computed<SelectedMarkNote[]>(() =>
  markItems.value
    .filter((item) => item.presence === "present")
    .map((item) => {
      const entries = quickFeatures.value.filter(
        (entry) => entry.presence === "present" && roomFeatureCodeToMark(entry.code) === item.code,
      );
      const entry = entries.find((candidate) => candidate.has_note) ?? entries[0];
      if (!entry) return null;
      return {
        markCode: item.code,
        featureCode: entry.code,
        label: item.label,
        color: item.color,
        note: entry.note ?? "",
        hasNote: entry.has_note,
        version: entry.version,
        quantity: entry.quantity,
        flagValue: entry.flag_value,
      };
    })
    .filter((note): note is SelectedMarkNote => note !== null),
);

const noteEditor = ref<NoteEditorState | null>(null);
const savingNote = ref(false);
const noteError = ref("");

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiClientError ? error.message : fallback;
}

function livingStatusOptionStyle(status: LivingStatus, selected: boolean) {
  const color = livingStatusColor(status);
  if (selected) return { color: "#ffffff", background: color, borderColor: color };
  return { color: "#111111", background: "#ffffff", borderColor: color };
}

function selectLivingStatus(status: LivingStatus) {
  if (!room.value || !editable.value || submitting.value) return;
  draft.livingStatus = status;
}

function toggleQuickFeature(code: RoomMarkCode) {
  if (!editable.value || submitting.value) return;
  const turningOff = quickFeatures.value.some(
    (entry) => roomFeatureCodeToMark(entry.code) === code && entry.presence === "present",
  );
  const targets = pickMarkToggleTargets(quickFeatures.value, code);
  for (const item of targets) {
    if (turningOff) {
      item.presence = "unregistered";
      item.quantity = null;
      item.flag_value = null;
    } else {
      item.presence = "present";
      if (item.value_kind === "quantity") {
        item.quantity = 1;
        item.flag_value = null;
      } else {
        item.quantity = null;
        item.flag_value = true;
      }
    }
  }
}

function openNoteEditor(item: SelectedMarkNote): void {
  if (!editable.value || savingNote.value) return;
  noteEditor.value = {
    markCode: item.markCode,
    featureCode: item.featureCode,
    label: item.label,
    color: item.color,
    version: item.version,
    quantity: item.quantity,
    flagValue: item.flagValue,
    text: item.note,
  };
  noteError.value = "";
}

function closeNoteEditor(): void {
  if (savingNote.value) return;
  noteEditor.value = null;
  noteError.value = "";
}

function onNoteEditorInput(event: unknown): void {
  const value = (event as { detail?: { value?: string } }).detail?.value ?? "";
  if (noteEditor.value) noteEditor.value.text = value;
  noteError.value = "";
}

async function saveNoteEditor(): Promise<void> {
  const editor = noteEditor.value;
  if (!editable.value || !editor || savingNote.value || !roomId.value) return;
  savingNote.value = true;
  noteError.value = "";
  try {
    const data = await updateRoomFeatures(roomId.value, {
      items: [
        {
          code: editor.featureCode,
          version: editor.version,
          presence: "present",
          quantity: editor.quantity,
          flag_value: editor.flagValue,
          note: editor.text.trim() || null,
        },
      ],
    });
    const updated = data.items.find((item) => item.code === editor.featureCode);
    if (updated) {
      for (const feature of [...serverFeatures.value, ...quickFeatures.value]) {
        if (feature.code !== updated.code) continue;
        feature.note = editor.text.trim() || null;
        feature.has_note = updated.has_note;
        feature.version = updated.version;
      }
    }
    uni.showToast({ title: "备注已保存", icon: "success" });
    noteEditor.value = null;
  } catch (error) {
    noteError.value = errorText(error, "备注保存失败，请稍后重试");
  } finally {
    savingNote.value = false;
  }
}

async function load() {
  if (!roomId.value) return;
  loading.value = true;
  errorMessage.value = "";
  try {
    const [nextRoom, features] = await Promise.all([
      getRoom(roomId.value),
      listRoomFeatures(roomId.value, true),
    ]);
    room.value = nextRoom;
    Object.assign(draft, createRoomDraft(nextRoom));
    ownerVoice.value = nextRoom.owner_voice;
    baseline.value = {
      livingStatus: nextRoom.living_status,
      roomTags: [...nextRoom.room_tags],
      ownerVoice: nextRoom.owner_voice,
      version: nextRoom.version,
    };
    serverFeatures.value = features.items;
    quickFeatures.value = features.items.map((entry) => ({ ...entry }));
  } catch (error) {
    room.value = null;
    errorMessage.value = errorText(error, "户号设置加载失败，请稍后重试");
  } finally {
    loading.value = false;
  }
}

function goBack() {
  uni.navigateBack();
}

async function submit() {
  if (!room.value || submitting.value) return;
  const baselineSnapshot = baseline.value;
  if (!baselineSnapshot) return;
  validationMessage.value = "";
  errorMessage.value = "";
  const result = validateRoomDraft(draft, baselineSnapshot.version);
  if (!result.ok) {
    validationMessage.value = result.message;
    return;
  }
  const nextVoice = ownerVoice.value.trim();
  if (nextVoice.length > 500) {
    validationMessage.value = "业主原声不能超过 500 个字符";
    return;
  }
  const patch: Parameters<typeof updateRoom>[1] = { version: baselineSnapshot.version };
  if (draft.livingStatus !== baselineSnapshot.livingStatus) {
    patch.living_status = draft.livingStatus;
  }
  const nextTags = result.value.room_tags ?? [];
  const sameTags =
    nextTags.length === baselineSnapshot.roomTags.length &&
    nextTags.every((item, index) => item === baselineSnapshot.roomTags[index]);
  if (!sameTags) patch.room_tags = nextTags;
  if (nextVoice !== baselineSnapshot.ownerVoice) patch.owner_voice = nextVoice;
  const changedFeatures: UpdateRoomFeatureItemInput[] = [];
  for (const item of quickFeatures.value) {
    const original = serverFeatures.value.find((entry) => entry.code === item.code);
    if (!original) continue;
    if (
      original.presence === item.presence &&
      original.quantity === item.quantity &&
      original.flag_value === item.flag_value
    ) {
      continue;
    }
    changedFeatures.push({
      code: item.code,
      version: original.version,
      presence: item.presence,
      quantity: item.quantity,
      flag_value: item.flag_value,
      note: null,
    });
  }
  if (Object.keys(patch).length === 1 && !changedFeatures.length) {
    uni.navigateBack();
    return;
  }
  submitting.value = true;
  try {
    if (Object.keys(patch).length > 1) {
      room.value = await updateRoom(room.value.room_id, patch);
      // 第一步写成功后服务端版本已经前进；不同步 baseline，第二次点保存还拿旧版本提交，必然 409。
      baseline.value = {
        livingStatus: draft.livingStatus,
        roomTags: [...(patch.room_tags ?? baselineSnapshot.roomTags)],
        ownerVoice: patch.owner_voice ?? baselineSnapshot.ownerVoice,
        version: room.value.version,
      };
    }
    if (changedFeatures.length) {
      await updateRoomFeatures(room.value.room_id, { items: changedFeatures });
    }
    uni.showToast({ title: "户号设置已保存", icon: "success" });
    uni.navigateBack();
  } catch (error) {
    errorMessage.value = errorText(error, "户号设置保存失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
}

onLoad((options) => {
  roomId.value = typeof options?.room_id === "string" ? options.room_id : "";
  void load();
});
</script>

<template>
  <RoomRegisterPageShell
    title="户号设置"
    :identity="identity"
    :page-state="pageState"
    state-title="正在准备户号设置"
    :state-description="errorMessage || '当前账号无权修改户号设置。'"
    state-action-label="重新加载"
    :error-message="errorMessage || validationMessage"
    :submitting="submitting"
    save-label="保存"
    data-testid="room-settings-page"
    @back="goBack"
    @save="submit"
    @state-action="load"
  >
    <view data-testid="room-sheet-remark">
      <AppFormField
        v-model="draft.roomTags"
        label="备注"
        placeholder="记录住户相关备注信息"
        :maxlength="320"
        :disabled="!editable || submitting"
      />
    </view>
    <view data-testid="room-sheet-owner-voice">
      <AppFormField
        v-model="ownerVoice"
        label="业主原声"
        placeholder="记录业主提出的问题及沟通内容"
        :maxlength="500"
        :disabled="!editable || submitting"
      />
    </view>
    <view v-if="room" class="living" data-testid="room-sheet-living">
      <text class="section-title">居住状态</text>
      <view v-for="group in LIVING_STATUS_GROUPS" :key="group.label" class="status-group">
        <text class="status-group__label">{{ group.label }}</text>
        <view class="status-options" :class="{ 'status-options--single': group.options.length === 1 }">
          <button
            v-for="option in group.options"
            :key="option.value"
            class="status-option"
            :class="{
              'status-option--selected': draft.livingStatus === option.value,
              'status-option--disabled': !editable || submitting,
            }"
            :style="livingStatusOptionStyle(option.value, draft.livingStatus === option.value)"
            :aria-label="`设为${option.label}`"
            :aria-pressed="draft.livingStatus === option.value"
            :disabled="!editable || submitting"
            @click="selectLivingStatus(option.value)"
          >
            {{ option.label }}
          </button>
        </view>
      </view>
    </view>
    <view class="identify" data-testid="room-sheet-marks">
      <text class="section-title">识别标注</text>
      <view class="marks">
        <view
          v-for="item in markItems"
          :key="item.code"
          class="mark"
          :class="{ 'mark--selected': item.presence === 'present' }"
          role="button"
          :aria-pressed="item.presence === 'present'"
          @click="toggleQuickFeature(item.code)"
        >
          <view class="mark__dot" :style="{ background: item.color }" />
          <text>{{ item.label }}</text>
        </view>
      </view>
      <view v-if="selectedMarkNotes.length" class="mark-notes" data-testid="room-sheet-mark-notes">
        <template v-for="item in selectedMarkNotes" :key="item.markCode">
          <view
            class="mark-note"
            :class="{ 'mark-note--filled': item.hasNote }"
            role="button"
            :data-testid="`room-sheet-mark-note-${item.markCode}`"
            @click="openNoteEditor(item)"
          >
            <view class="mark__dot" :style="{ background: item.color }" />
            <text>{{ item.label }}备注</text>
          </view>
          <view v-if="noteEditor && noteEditor.markCode === item.markCode" class="note-editor" data-testid="room-sheet-note-editor">
            <view class="note-editor__head">
              <text>{{ noteEditor.label }}备注</text>
              <text>{{ noteEditor.text.length }} / 300</text>
            </view>
            <textarea
              class="note-editor__input"
              :value="noteEditor.text"
              :maxlength="300"
              :disabled="savingNote"
              placeholder="例：2 岁半，周六上午在家，午睡到 14:00"
              @input="onNoteEditorInput"
            />
            <text v-if="noteError" class="note-editor__error">{{ noteError }}</text>
            <view class="note-editor__actions">
              <button class="note-editor__cancel" :disabled="savingNote" @click="closeNoteEditor">取消</button>
              <button class="note-editor__save" :disabled="savingNote" @click="saveNoteEditor">{{ savingNote ? "保存中…" : "保存" }}</button>
            </view>
          </view>
        </template>
      </view>
      <AppStatePanel v-if="loading" kind="loading" title="正在读取特征" description="" />
    </view>
  </RoomRegisterPageShell>
</template>

<style scoped lang="scss">
@use "@/styles/tokens.scss" as *;

.section-title { color: $color-text-muted; font-size: 24rpx; font-weight: 650; }
.living, .identify { display: flex; flex-direction: column; gap: 12rpx; }
.status-group { display: flex; flex-direction: column; gap: 8rpx; }
.status-group__label { color: $color-text-muted; font-size: 22rpx; font-weight: 650; }
.status-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12rpx; }
.status-options--single { grid-template-columns: minmax(0, 1fr); }
.status-option { display: flex; min-height: 88rpx; padding: 0 18rpx; align-items: center; justify-content: center; border: 4rpx solid $color-border; border-radius: 18rpx; color: $color-text-primary; font-size: 30rpx; font-weight: 750; background: $color-surface; }
.status-option--selected { color: #fff; font-weight: 800; }
.status-option--disabled { opacity: .55; }
.marks, .mark-notes { display: flex; flex-wrap: wrap; gap: 10rpx; }
.mark, .mark-note { position: relative; display: inline-flex; min-height: 56rpx; padding: 0 14rpx; align-items: center; gap: 8rpx; color: $color-text-secondary; font-size: 21rpx; font-weight: 650; background: $color-surface-subtle; border: 2rpx solid transparent; border-radius: 999rpx; }
.mark--selected, .mark-note--filled { color: $color-primary-text; background: $color-primary-soft; border-color: $color-primary; font-weight: 800; }
.mark-note { color: $color-primary-text; background: #fff; border-color: $color-primary-border; }
.mark__dot { width: 12rpx; height: 12rpx; flex: 0 0 auto; border-radius: 50%; }
.note-editor { display: flex; flex: 1 1 100%; padding: 16rpx; flex-direction: column; gap: 12rpx; background: $color-surface-subtle; border-radius: 16rpx; }
.note-editor__head { display: flex; align-items: center; justify-content: space-between; color: $color-text-primary; font-size: 22rpx; font-weight: 700; }
.note-editor__input { width: 100%; min-height: 96rpx; padding: 14rpx 16rpx; color: $color-text-primary; font-size: 22rpx; line-height: 34rpx; background: #fcfaf8; border: 2rpx solid $color-border; border-radius: 16rpx; box-sizing: border-box; }
.note-editor__error { color: $color-error; font-size: 20rpx; }
.note-editor__actions { display: flex; justify-content: flex-end; gap: 12rpx; }
.note-editor__cancel, .note-editor__save { min-height: 56rpx; margin: 0; padding: 0 28rpx; border-radius: 999rpx; font-size: 22rpx; font-weight: 800; }
.note-editor__cancel::after, .note-editor__save::after { border: 0; }
.note-editor__save { color: $color-text-inverse; background: $color-primary; border: 0; }
</style>
