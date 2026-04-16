import client from "./client";
import type { Settings, ApiKeyInfo, ModelInfo } from "@/types";

export async function getSettings(): Promise<Settings> {
  const res = await client.get("/settings");
  return res.data;
}

export async function updateSettings(data: Partial<Settings>): Promise<Settings> {
  const res = await client.put("/settings", data);
  return res.data;
}

export async function getApiKeys(): Promise<ApiKeyInfo[]> {
  const res = await client.get("/settings/api-keys");
  return res.data;
}

export async function updateApiKey(name: string, value: string): Promise<void> {
  await client.put("/settings/api-keys", { name, value });
}

export async function deleteApiKey(name: string): Promise<void> {
  await client.delete(`/settings/api-keys/${name}`);
}

export async function getModels(provider: string): Promise<ModelInfo[]> {
  const res = await client.get(`/models/${provider}`);
  return res.data.models;
}
