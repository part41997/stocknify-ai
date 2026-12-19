import { apiRequest } from "@/lib/api/client";
import type { FinancialSummary } from "@/types/api";

export function getQuarterlyFinancials(symbol: string, exchange = "NSE") {
  return apiRequest<FinancialSummary>(`/financials/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}
