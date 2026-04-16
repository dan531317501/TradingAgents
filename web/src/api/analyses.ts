import client from "./client";
import type { Analysis, AnalysisCreate, AnalysisDetail, AnalysisList, Stats } from "@/types";

export async function createAnalysis(data: AnalysisCreate): Promise<Analysis> {
  const res = await client.post("/analyses", data);
  return res.data;
}

export async function listAnalyses(params: {
  page?: number;
  per_page?: number;
  ticker?: string;
  status?: string;
  decision?: string;
}): Promise<AnalysisList> {
  const res = await client.get("/analyses", { params });
  return res.data;
}

export async function getAnalysis(id: string): Promise<AnalysisDetail> {
  const res = await client.get(`/analyses/${id}`);
  return res.data;
}

export async function deleteAnalysis(id: string): Promise<void> {
  await client.delete(`/analyses/${id}`);
}

export async function cancelAnalysis(id: string): Promise<void> {
  await client.post(`/analyses/${id}/cancel`);
}

export async function getStats(): Promise<Stats> {
  const res = await client.get("/analyses/stats");
  return res.data;
}
