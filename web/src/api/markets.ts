import client from "./client";
import type { MarketCode, MarketDetectResponse, MarketPopularItem } from "@/types";

export async function detectMarket(ticker: string): Promise<MarketDetectResponse> {
  const res = await client.get("/markets/detect", { params: { ticker } });
  return res.data;
}

export async function getPopularTickers(market: MarketCode): Promise<MarketPopularItem[]> {
  const res = await client.get("/markets/popular", { params: { market } });
  return res.data;
}
