import { computed, ref } from "vue";
import { defineStore } from "pinia";

import {
  mergePendingRoomEdits,
  pendingRoomEditHasChanges,
  type PendingRoomEdit,
} from "@/pages/building/model";

export const useRoomPendingEditsStore = defineStore("room-pending-edits", () => {
  const edits = ref<Record<string, PendingRoomEdit>>({});

  const count = computed(() => Object.keys(edits.value).length);
  const rooms = computed(() => Object.values(edits.value));

  function get(roomId: string): PendingRoomEdit | undefined {
    return edits.value[roomId];
  }

  function queue(next: PendingRoomEdit): PendingRoomEdit | null {
    const merged = mergePendingRoomEdits(edits.value[next.roomId], next);
    if (!pendingRoomEditHasChanges(merged)) {
      drop(next.roomId);
      return null;
    }
    edits.value = { ...edits.value, [next.roomId]: merged };
    return merged;
  }

  function replace(next: PendingRoomEdit): PendingRoomEdit | null {
    if (!pendingRoomEditHasChanges(next)) {
      drop(next.roomId);
      return null;
    }
    edits.value = { ...edits.value, [next.roomId]: { ...next } };
    return edits.value[next.roomId] ?? null;
  }

  function drop(roomId: string) {
    if (!(roomId in edits.value)) return;
    const rest = { ...edits.value };
    delete rest[roomId];
    edits.value = rest;
  }

  function clear() {
    edits.value = {};
  }

  return { edits, count, rooms, get, queue, replace, drop, clear };
});
