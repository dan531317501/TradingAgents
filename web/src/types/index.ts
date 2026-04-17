export interface Analysis {
  id: string;
  ticker: string;
  analysis_date: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  decision: string | null;
  confidence: number | null;
  config_snapshot: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalysisDetail extends Analysis {
  reports: Record<string, string>;
  full_state: Record<string, unknown>;
}

export interface AnalysisCreate {
  ticker: string;
  analysis_date: string;
  analysts: string[];
  research_depth: number;
  llm_provider?: string;
  deep_think_llm?: string;
  quick_think_llm?: string;
  backend_url?: string;
  output_language?: string;
}

export interface AnalysisList {
  items: Analysis[];
  total: number;
  page: number;
  per_page: number;
}

export interface Stats {
  total: number;
  completed: number;
  running: number;
  success_rate: number;
}

export interface Settings {
  llm_provider: string;
  deep_think_llm: string;
  quick_think_llm: string;
  backend_url: string;
  output_language: string;
  max_debate_rounds: number;
  max_risk_discuss_rounds: number;
  google_thinking_level: string | null;
  openai_reasoning_effort: string | null;
  anthropic_effort: string | null;
}

export interface ApiKeyInfo {
  name: string;
  is_set: boolean;
  updated_at: string | null;
}

export interface WSMessage {
  type: string;
  agent?: string;
  team?: string;
  content?: string;
  section?: string;
  status?: string;
  progress?: number;
  decision?: string;
  confidence?: number;
  full_report?: string;
  llm_calls?: number;
  tool_calls?: number;
  tokens_in?: number;
  tokens_out?: number;
  elapsed_seconds?: number;
  message?: string;
  recoverable?: boolean;
  timestamp?: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  description?: string;
}

export type MarketCode = "US" | "HK" | "CN";

export interface MarketDetectResponse {
  market: MarketCode;
  ticker: string;
  company_name: string | null;
}

export interface MarketPopularItem {
  ticker: string;
  name: string;
}
