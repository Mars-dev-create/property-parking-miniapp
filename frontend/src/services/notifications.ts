import { request } from "@/api/request";

export type NotificationType = "system" | "payment" | "team";

export type NotificationTargetData = {
  route: string;
  label: string;
};

export type NotificationListItemData = {
  notification_id: string;
  notification_type: NotificationType;
  title: string;
  content_summary: string;
  tenant_id: string;
  tenant_name: string;
  community_id: string | null;
  community_name: string | null;
  business_type: string;
  business_id: string | null;
  target: NotificationTargetData | null;
  read_at: string | null;
  is_read: boolean;
  created_at: string;
};

export type NotificationListData = {
  items: NotificationListItemData[];
  next_cursor: string | null;
  has_more: boolean;
};

export type NotificationUnreadCountData = {
  count: number;
  notification_type: NotificationType | null;
};

export type NotificationReadData = {
  notification_id: string;
  read_at: string;
  idempotent_replay: boolean;
};

export type NotificationReadAllData = {
  updated_count: number;
  read_at: string;
  notification_type: NotificationType | null;
};

function typeQuery(notificationType?: NotificationType): string {
  return notificationType ? `&type=${notificationType}` : "";
}

export async function listNotifications(
  cursor?: string,
  pageSize = 20,
  notificationType?: NotificationType,
): Promise<NotificationListData> {
  const query = [
    cursor ? `cursor=${encodeURIComponent(cursor)}` : "",
    `page_size=${pageSize}`,
    notificationType ? `type=${notificationType}` : "",
  ]
    .filter(Boolean)
    .join("&");
  return (
    await request<NotificationListData>({
      path: `/notifications?${query}`,
    })
  ).data;
}

export async function getNotificationUnreadCount(
  notificationType?: NotificationType,
): Promise<NotificationUnreadCountData> {
  return (
    await request<NotificationUnreadCountData>({
      path: notificationType
        ? `/notifications/unread-count?type=${notificationType}`
        : "/notifications/unread-count",
    })
  ).data;
}

export async function markNotificationRead(
  notificationId: string,
): Promise<NotificationReadData> {
  return (
    await request<NotificationReadData>({
      path: `/notifications/${encodeURIComponent(notificationId)}/read`,
      method: "POST",
    })
  ).data;
}

export async function markAllNotificationsRead(
  notificationType?: NotificationType,
): Promise<NotificationReadAllData> {
  return (
    await request<NotificationReadAllData>({
      path: notificationType
        ? `/notifications/read-all?type=${notificationType}`
        : "/notifications/read-all",
      method: "POST",
    })
  ).data;
}
