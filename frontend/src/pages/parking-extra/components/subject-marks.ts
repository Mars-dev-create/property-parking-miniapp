import {
  listRoomFeatures,
  type RoomFeatureItemData,
} from "@/services/buildings";
import type { ParkingSubjectBindingData } from "@/services/parking";
import {
  ROOM_MARK_CODES,
  roomFeatureCodeToMark,
  type RoomMarkCode,
} from "@/domain/people/room-marks";

type RoomMarkByRoom = Map<string, Set<RoomMarkCode>>;

function presentMarks(items: readonly RoomFeatureItemData[]): Set<RoomMarkCode> {
  const marks = new Set<RoomMarkCode>();
  for (const item of items) {
    if (item.presence !== "present") continue;
    const mark = roomFeatureCodeToMark(item.code);
    if (mark) marks.add(mark);
  }
  return marks;
}

export async function loadParkingSubjectMarks(
  bindings: readonly ParkingSubjectBindingData[],
  readable: boolean,
): Promise<Record<string, RoomMarkCode[]>> {
  if (!readable || !bindings.length) return {};

  const roomIds = new Set(
    bindings.flatMap((binding) =>
      (binding.subject.assets ?? [])
        .filter((asset) => asset.asset_type === "room")
        .map((asset) => asset.asset_id),
    ),
  );
  const marksByRoom: RoomMarkByRoom = new Map();

  await Promise.all(
    [...roomIds].map(async (roomId) => {
      try {
        const result = await listRoomFeatures(roomId);
        marksByRoom.set(roomId, presentMarks(result.items));
      } catch {
        // 主体列表不因单个房间特征无权读取或请求失败而变成错误态。
      }
    }),
  );

  const result: Record<string, RoomMarkCode[]> = {};
  for (const binding of bindings) {
    const marks = new Set<RoomMarkCode>();
    for (const asset of binding.subject.assets ?? []) {
      if (asset.asset_type !== "room") continue;
      for (const mark of marksByRoom.get(asset.asset_id) ?? []) marks.add(mark);
    }
    result[binding.binding_id] = ROOM_MARK_CODES.filter((code) => marks.has(code));
  }
  return result;
}
