import { apiRequest } from "@/lib/api/client";
import type { CapabilityStatus, LatestReportItem, ResearchJob, ResearchReport } from "@/types/api";

export function getCapability(path: string): Promise<CapabilityStatus> {
  return apiRequest<CapabilityStatus>(path);
}

export function startResearchJob(query: string, exchange = "NSE") {
  return apiRequest<ResearchJob>("/research/jobs", {
    method: "POST",
    body: { query, exchange },
  });
}

export function getResearchJob(jobId: string) {
  return apiRequest<ResearchJob>(`/research/jobs/${jobId}`);
}

export function getLatestReports() {
  return apiRequest<{ status: string; items: LatestReportItem[] }>("/research/reports");
}

export function getLatestResearchReport(symbol: string, exchange = "NSE") {
  return apiRequest<ResearchReport>(`/research/${encodeURIComponent(symbol)}`, {
    query: { exchange },
  });
}
