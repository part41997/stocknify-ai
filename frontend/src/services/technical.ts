import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_TECHNICAL } from "@/lib/fixtures/demo";
import type { TechnicalReport } from "@/types/api";

export function getTechnicalAnalysis(symbol: string, exchange = "NSE", interval = "1d") {
  if (useDemoFixtures()) {
    return Promise.resolve({ ...DEMO_TECHNICAL, symbol, exchange, interval });
  }
  return apiRequest<TechnicalReport>(`/analysis/technical/${encodeURIComponent(symbol)}`, {
    query: { exchange, interval },
  });
}
