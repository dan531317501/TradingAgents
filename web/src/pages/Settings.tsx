import { useEffect, useState } from "react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { useSettingsStore } from "@/stores/settingsStore";
import { Eye, EyeOff, Save, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Settings as SettingsData } from "@/types";

const PROVIDERS = [
  { id: "openai", label: "OpenAI" },
  { id: "anthropic", label: "Anthropic" },
  { id: "google", label: "Google" },
  { id: "xai", label: "xAI (Grok)" },
  { id: "deepseek", label: "DeepSeek" },
  { id: "qwen", label: "Qwen (DashScope)" },
  { id: "glm", label: "GLM (Zhipu)" },
  { id: "openrouter", label: "OpenRouter" },
  { id: "ollama", label: "Ollama (Local)" },
];

const CUSTOM_URL_PROVIDERS = new Set(["openai", "ollama", "openrouter"]);

const API_KEY_NAMES = [
  "OPENAI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY",
  "XAI_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY",
  "ZHIPU_API_KEY", "OPENROUTER_API_KEY", "ALPHA_VANTAGE_API_KEY",
];

type Section = "llm" | "apikeys" | "general";

export default function Settings() {
  const { settings, apiKeys, models, fetchSettings, updateSettings, fetchApiKeys, updateApiKey, deleteApiKey, fetchModels } = useSettingsStore();
  const [section, setSection] = useState<Section>("llm");
  const [keyInputs, setKeyInputs] = useState<Record<string, string>>({});
  const [showKey, setShowKey] = useState<Record<string, boolean>>({});

  useEffect(() => {
    void fetchSettings();
    void fetchApiKeys();
  }, [fetchSettings, fetchApiKeys]);

  useEffect(() => {
    if (settings?.llm_provider) {
      void fetchModels(settings.llm_provider);
    }
  }, [settings?.llm_provider, fetchModels]);

  if (!settings) return <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">Loading... 加载中...</div>;

  const handleSaveSettings = async (patch: Partial<SettingsData>) => {
    await updateSettings(patch);
  };

  const handleProviderChange = async (provider: string) => {
    await fetchModels(provider);
    const { models: newModels } = useSettingsStore.getState();
    const deepModel = newModels.find((m) => m.id !== "custom")?.id ?? "";
    const quickModel = newModels.find((m) => m.id !== "custom")?.id ?? "";
    await updateSettings({ llm_provider: provider, deep_think_llm: deepModel, quick_think_llm: quickModel });
  };

  const handleSaveKey = async (name: string) => {
    const val = keyInputs[name];
    if (val) {
      await updateApiKey(name, val);
      setKeyInputs((prev) => ({ ...prev, [name]: "" }));
    }
  };

  const showBackendUrl = CUSTOM_URL_PROVIDERS.has(settings.llm_provider);

  const sections: { id: Section; label: string }[] = [
    { id: "llm", label: "LLM Configuration LLM 配置" },
    { id: "apikeys", label: "API Keys 密钥管理" },
    { id: "general", label: "General 通用设置" },
  ];

  return (
    <>
      <ContextPanel title="Settings 设置">
        {sections.map((s) => (
          <button
            type="button"
            key={s.id}
            onClick={() => setSection(s.id)}
            className={cn(
              "w-full text-left px-3 py-2 rounded-md text-sm",
              section === s.id ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]" : "text-[var(--color-text-secondary)]",
            )}
          >
            {s.label}
          </button>
        ))}
      </ContextPanel>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-2xl space-y-6">
          {section === "llm" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">LLM Configuration LLM 配置</h2>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Provider 提供商</label>
                  <select
                    value={settings.llm_provider}
                    onChange={(e) => void handleProviderChange(e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  >
                    {PROVIDERS.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Deep Think Model 深度思考模型</label>
                  <select
                    value={settings.deep_think_llm}
                    onChange={(e) => void handleSaveSettings({ deep_think_llm: e.target.value })}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  >
                    {models.length > 0
                      ? models.map((m) => <option key={m.id} value={m.id}>{m.name} ({m.id})</option>)
                      : <option value={settings.deep_think_llm}>{settings.deep_think_llm}</option>
                    }
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Quick Think Model 快速思考模型</label>
                  <select
                    value={settings.quick_think_llm}
                    onChange={(e) => void handleSaveSettings({ quick_think_llm: e.target.value })}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  >
                    {models.length > 0
                      ? models.map((m) => <option key={m.id} value={m.id}>{m.name} ({m.id})</option>)
                      : <option value={settings.quick_think_llm}>{settings.quick_think_llm}</option>
                    }
                  </select>
                </div>
                {showBackendUrl && (
                  <div>
                    <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Backend URL 后端地址</label>
                    <input
                      value={settings.backend_url}
                      onChange={(e) => void handleSaveSettings({ backend_url: e.target.value })}
                      className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                    />
                    <p className="text-xs text-[var(--color-text-muted)] mt-1">
                      Only needed for custom API endpoints 仅自定义 API 端点时需要
                    </p>
                  </div>
                )}
              </div>
            </>
          )}

          {section === "apikeys" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">API Keys 密钥管理</h2>
              <div className="space-y-3">
                {API_KEY_NAMES.map((name) => {
                  const existing = apiKeys.find((k) => k.name === name);
                  return (
                    <div key={name} className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-3">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-mono text-[var(--color-text-primary)]">{name}</span>
                        {existing && (
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-[var(--color-accent-green)]">Set 已设置</span>
                            <button type="button" onClick={() => void deleteApiKey(name)} className="text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]">
                              <Trash2 size={12} />
                            </button>
                          </div>
                        )}
                      </div>
                      <div className="flex gap-2">
                        <div className="relative flex-1">
                          <input
                            type={showKey[name] ? "text" : "password"}
                            value={keyInputs[name] || ""}
                            onChange={(e) => setKeyInputs((prev) => ({ ...prev, [name]: e.target.value }))}
                            placeholder={existing ? "Enter new value to update 输入新值以更新" : "Enter API key 输入密钥"}
                            className="w-full px-3 py-1.5 pr-8 bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)]"
                          />
                          <button
                            type="button"
                            onClick={() => setShowKey((prev) => ({ ...prev, [name]: !prev[name] }))}
                            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]"
                          >
                            {showKey[name] ? <EyeOff size={14} /> : <Eye size={14} />}
                          </button>
                        </div>
                        <button
                          type="button"
                          onClick={() => void handleSaveKey(name)}
                          disabled={!keyInputs[name]}
                          className="px-3 py-1.5 bg-[var(--color-accent-blue)] text-white rounded text-sm disabled:opacity-40"
                        >
                          <Save size={14} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {section === "general" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">General 通用设置</h2>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Output Language 输出语言</label>
                  <input
                    value={settings.output_language}
                    onChange={(e) => void handleSaveSettings({ output_language: e.target.value })}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Default Debate Rounds 默认辩论轮数</label>
                  <input
                    type="number"
                    value={settings.max_debate_rounds}
                    onChange={(e) => void handleSaveSettings({ max_debate_rounds: parseInt(e.target.value, 10) })}
                    min={1}
                    max={10}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  />
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
