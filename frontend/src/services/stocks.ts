import { apiRequest } from "@/lib/api/client";
import type { CapabilityStatus, StockSummary } from "@/types/api";

export function getStockCapability(): Promise<CapabilityStatus> {
  return apiRequest<CapabilityStatus>("/stocks/capability");
}

export function searchStocks(query: string, exchange?: "NSE" | "BSE"): Promise<StockSummary[]> {
  return apiRequest<StockSummary[]>("/stocks/search", {
    query: { q: query, exchange },
  });
}
