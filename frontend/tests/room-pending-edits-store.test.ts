import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";

import { useRoomPendingEditsStore } from "@/stores/room-pending-edits";

describe("room pending edits store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("counts distinct rooms and replaces a room snapshot", () => {
    const store = useRoomPendingEditsStore();
    store.queue({ roomId: "room-1", version: 1, customer_type: "A" });
    store.queue({ roomId: "room-2", version: 1, living_status: "long_stay" });
    expect(store.count).toBe(2);
    store.replace({ roomId: "room-1", version: 1, customer_type: "B" });
    expect(store.get("room-1")?.customer_type).toBe("B");
    expect(store.get("room-1")?.living_status).toBeUndefined();
    store.drop("room-1");
    expect(store.count).toBe(1);
  });
});
