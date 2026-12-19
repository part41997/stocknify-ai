import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_DASHBOARD, DEMO_QUOTE } from "@/lib/fixtures/demo";
import type { CapabilityStatus, HistoricalBar, MarketOverview, Quote } from "@/types/api";

export function getMarketCapability(): Promise<CapabilityStatus> {
  return apiRequest<CapabilityStatus>("/market/capability");
}

export function getMarketOverview(): Promise<MarketOverview> {
  if (useDemoFixtures()) {
    return Promise.resolve(DEMO_DASHBOARD.overview);
  }
  return apiRequest<MarketOverview>("/market/overview");
}

export function getQuote(symbol: string, exchange = "NSE"): Promise<Quote> {
  if (useDemoFixtures()) {
    return Promise.resolve({ ...DEMO_QUOTE, symbol: symbol.toUpperCase(), exchange });
  }
  return apiRequest<Quote>(`/market/quote/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}

export function getHistory(symbol: string, exchange = "NSE"): Promise<HistoricalBar[]> {
  if (useDemoFixtures()) {
    return Promise.resolve([]);
  }
  return apiRequest<HistoricalBar[]>(`/market/history/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}

export function getIntradaySnapshot(symbol: string, exchange = "NSE") {
  return apiRequest<Record<string, unknown>>(`/market/intraday/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}
