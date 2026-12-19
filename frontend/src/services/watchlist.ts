import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_DASHBOARD } from "@/lib/fixtures/demo";
import type { WatchlistResponse } from "@/types/api";

export function getWatchlist(): Promise<WatchlistResponse> {
  if (useDemoFixtures()) {
    return Promise.resolve(DEMO_DASHBOARD.watchlist);
  }
  return apiRequest<WatchlistResponse>("/watchlist");
}

export function addWatchlistItem(symbol: string, exchange = "NSE", name?: string) {
  if (useDemoFixtures()) {
    return Promise.resolve({ status: "ok", storage: "demo_fixture", item: { symbol, exchange, name } });
  }
  return apiRequest("/watchlist", {
    method: "POST",
    body: { symbol, exchange, name },
  });
}

export function removeWatchlistItem(symbol: string, exchange = "NSE") {
  if (useDemoFixtures()) {
    return Promise.resolve({ status: "ok", storage: "demo_fixture" });
  }
  return apiRequest(`/watchlist/${encodeURIComponent(symbol)}`, {
    method: "DELETE",
    query: { exchange },
  });
}
