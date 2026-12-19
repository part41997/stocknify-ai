import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import type { CapabilityStatus, CombinedPrediction, PerformanceSummary, PredictionHistoryResponse } from "@/types/api";

export function getPredictionCapability(): Promise<CapabilityStatus> {
  return apiRequest<CapabilityStatus>("/predictions/capability");
}

export function getPredictionPerformance(): Promise<PerformanceSummary> {
  if (useDemoFixtures()) {
    return Promise.resolve({
      status: "ok",
      tracked_predictions: 0,
      disclaimer: "DEMO FIXTURES — UI development only.",
      models: {},
    });
  }
  return apiRequest<PerformanceSummary>("/predictions/performance");
}

export function getPredictionHistory(): Promise<PredictionHistoryResponse> {
  if (useDemoFixtures()) {
    return Promise.resolve({ status: "empty", database: "demo_fixture", items: [] });
  }
  return apiRequest<PredictionHistoryResponse>("/predictions/history");
}

export function getCombinedPrediction(symbol: string, exchange = "NSE") {
  return apiRequest<CombinedPrediction>(`/predictions/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}
