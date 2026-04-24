import { create } from "zustand";
import type { Analysis, Stats, WSMessage } from "@/types";

interface AgentMessage {
  id: string;
  type: string;
  agent: string;
  team: string;
  content: string;
  timestamp: string;
}

interface AgentStatus {
  agent: string;
  status: "pending" | "running" | "complete";
}

interface RunStats {
  llm_calls: number;
  tool_calls: number;
  tokens_in: number;
  tokens_out: number;
  elapsed_seconds: number;
}

interface ReportSections {
  [key: string]: string;
}

interface AnalysisStore {
  analyses: Analysis[];
  stats: Stats | null;
  activeAnalysisId: string | null;
  messages: AgentMessage[];
  agentStatuses: AgentStatus[];
  reportSections: ReportSections;
  runStats: RunStats;
  finalDecision: string | null;

  setAnalyses: (analyses: Analysis[]) => void;
  setStats: (stats: Stats) => void;
  setActiveAnalysis: (id: string | null) => void;
  addAnalysis: (analysis: Analysis) => void;
  removeAnalysis: (id: string) => void;
  updateAnalysis: (id: string, updates: Partial<Analysis>) => void;
  handleWSMessage: (msg: WSMessage) => void;
  resetStream: () => void;
}

let msgCounter = 0;

// Cap UI message buffer so the running task stream stays scannable. Newer
// messages overwrite the oldest ones once the cap is reached.
const MAX_MESSAGES = 100;

function appendCapped(messages: AgentMessage[], newMsg: AgentMessage): AgentMessage[] {
  if (messages.length < MAX_MESSAGES) return [...messages, newMsg];
  return [...messages.slice(messages.length - MAX_MESSAGES + 1), newMsg];
}

export const useAnalysisStore = create<AnalysisStore>((set, get) => ({
  analyses: [],
  stats: null,
  activeAnalysisId: null,
  messages: [],
  agentStatuses: [
    { agent: "market", status: "pending" },
    { agent: "sentiment", status: "pending" },
    { agent: "news", status: "pending" },
    { agent: "fundamentals", status: "pending" },
    { agent: "bull_researcher", status: "pending" },
    { agent: "bear_researcher", status: "pending" },
    { agent: "trader", status: "pending" },
    { agent: "risk", status: "pending" },
    { agent: "portfolio", status: "pending" },
  ],
  reportSections: {},
  runStats: { llm_calls: 0, tool_calls: 0, tokens_in: 0, tokens_out: 0, elapsed_seconds: 0 },
  finalDecision: null,

  setAnalyses: (analyses) => set({ analyses }),
  setStats: (stats) => set({ stats }),
  setActiveAnalysis: (id) => set({ activeAnalysisId: id }),
  addAnalysis: (analysis) =>
    set((state) => ({ analyses: [analysis, ...state.analyses] })),
  removeAnalysis: (id) =>
    set((state) => ({ analyses: state.analyses.filter((a) => a.id !== id) })),
  updateAnalysis: (id, updates) =>
    set((state) => ({
      analyses: state.analyses.map((a) =>
        a.id === id ? { ...a, ...updates } : a,
      ),
    })),

  handleWSMessage: (msg) => {
    switch (msg.type) {
      case "agent_message":
        set((state) => ({
          messages: appendCapped(state.messages, {
            id: `msg-${msgCounter++}`,
            type: msg.type,
            agent: msg.agent || "unknown",
            team: msg.team || "system",
            content: msg.content || "",
            timestamp: msg.timestamp || new Date().toISOString(),
          }),
        }));
        break;

      case "status_update":
        set((state) => ({
          agentStatuses: state.agentStatuses.map((s) =>
            s.agent === msg.agent
              ? { ...s, status: (msg.status as AgentStatus["status"]) || s.status }
              : s,
          ),
        }));
        break;

      case "report_section":
        set((state) => ({
          reportSections: {
            ...state.reportSections,
            [msg.section || "unknown"]: msg.content || "",
          },
          messages: appendCapped(state.messages, {
            id: `msg-${msgCounter++}`,
            type: "report_section",
            agent: msg.section || "report",
            team: "system",
            content: msg.content || "",
            timestamp: msg.timestamp || new Date().toISOString(),
          }),
        }));
        break;

      case "stats_update":
        set({
          runStats: {
            llm_calls: msg.llm_calls || 0,
            tool_calls: msg.tool_calls || 0,
            tokens_in: msg.tokens_in || 0,
            tokens_out: msg.tokens_out || 0,
            elapsed_seconds: msg.elapsed_seconds || 0,
          },
        });
        break;

      case "final_result":
        set({ finalDecision: msg.decision || null });
        break;

      case "task_complete":
        if (get().activeAnalysisId) {
          get().updateAnalysis(get().activeAnalysisId!, { status: "completed" });
        }
        break;

      case "error":
        set((state) => ({
          messages: appendCapped(state.messages, {
            id: `msg-${msgCounter++}`,
            type: "error",
            agent: "system",
            team: "system",
            content: msg.message || "Unknown error",
            timestamp: new Date().toISOString(),
          }),
        }));
        break;
    }
  },

  resetStream: () =>
    set({
      messages: [],
      agentStatuses: [
        { agent: "market", status: "pending" },
        { agent: "sentiment", status: "pending" },
        { agent: "news", status: "pending" },
        { agent: "fundamentals", status: "pending" },
        { agent: "bull_researcher", status: "pending" },
        { agent: "bear_researcher", status: "pending" },
        { agent: "trader", status: "pending" },
        { agent: "risk", status: "pending" },
        { agent: "portfolio", status: "pending" },
      ],
      reportSections: {},
      runStats: { llm_calls: 0, tool_calls: 0, tokens_in: 0, tokens_out: 0, elapsed_seconds: 0 },
      finalDecision: null,
    }),
}));
