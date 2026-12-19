import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_NEWS } from "@/lib/fixtures/demo";
import type { NewsReport } from "@/types/api";

export function getCompanyNews(symbol: string, exchange = "NSE", companyName?: string) {
  if (useDemoFixtures()) {
    return Promise.resolve({ ...DEMO_NEWS, symbol });
  }
  return apiRequest<NewsReport>(`/news/${encodeURIComponent(symbol)}`, {
    query: { exchange, company_name: companyName },
  });
}
