import { create } from "zustand";
import type { Settings, ApiKeyInfo, ModelInfo } from "@/types";
import * as settingsApi from "@/api/settings";

interface SettingsStore {
  settings: Settings | null;
  apiKeys: ApiKeyInfo[];
  models: ModelInfo[];
  loading: boolean;

  fetchSettings: () => Promise<void>;
  updateSettings: (data: Partial<Settings>) => Promise<void>;
  fetchApiKeys: () => Promise<void>;
  updateApiKey: (name: string, value: string) => Promise<void>;
  deleteApiKey: (name: string) => Promise<void>;
  fetchModels: (provider: string) => Promise<void>;
}

export const useSettingsStore = create<SettingsStore>((set) => ({
  settings: null,
  apiKeys: [],
  models: [],
  loading: false,

  fetchSettings: async () => {
    set({ loading: true });
    try {
      const settings = await settingsApi.getSettings();
      set({ settings });
    } finally {
      set({ loading: false });
    }
  },

  updateSettings: async (data) => {
    const settings = await settingsApi.updateSettings(data);
    set({ settings });
  },

  fetchApiKeys: async () => {
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },

  updateApiKey: async (name, value) => {
    await settingsApi.updateApiKey(name, value);
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },

  deleteApiKey: async (name) => {
    await settingsApi.deleteApiKey(name);
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },

  fetchModels: async (provider) => {
    try {
      const models = await settingsApi.getModels(provider);
      set({ models });
    } catch {
      set({ models: [] });
    }
  },
}));
