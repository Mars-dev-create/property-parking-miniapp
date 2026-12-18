import { request } from "@/api/request";

export type SettingsData = {
  in_app_notifications_enabled: boolean;
  wechat_notifications_enabled: boolean;
  version: number;
};

export type UpdateSettingsInput = SettingsData;

export async function getSettings(): Promise<SettingsData> {
  const response = await request<SettingsData>({ path: "/settings" });
  return response.data;
}

export async function updateSettings(input: UpdateSettingsInput): Promise<SettingsData> {
  const response = await request<SettingsData>({
    path: "/settings",
    method: "PUT",
    data: input,
  });
  return response.data;
}
