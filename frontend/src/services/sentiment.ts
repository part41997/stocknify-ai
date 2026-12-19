import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_SENTIMENT } from "@/lib/fixtures/demo";
import type { SentimentReport } from "@/types/api";

export function getSocialSentiment(symbol: string, exchange = "NSE", companyName?: string) {
  if (useDemoFixtures()) {
    return Promise.resolve({ ...DEMO_SENTIMENT, symbol });
  }
  return apiRequest<SentimentReport>(`/sentiment/${encodeURIComponent(symbol)}`, {
    query: { exchange, company_name: companyName },
  });
}
