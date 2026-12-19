import { apiRequest } from "@/lib/api/client";
import type { MonitorAlert, MonitorLog, SchedulerStatus } from "@/types/api";

export function getSchedulerStatus(): Promise<SchedulerStatus> {
  return apiRequest<SchedulerStatus>("/scheduler");
}

export function getSchedulerLogs(): Promise<{ status: string; items: MonitorLog[] }> {
  return apiRequest<{ status: string; items: MonitorLog[] }>("/scheduler/logs");
}

export function getSchedulerAlerts(): Promise<{ status: string; items: MonitorAlert[] }> {
  return apiRequest<{ status: string; items: MonitorAlert[] }>("/scheduler/alerts");
}

export function runSchedulerJob(jobKey: string): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(`/scheduler/jobs/${encodeURIComponent(jobKey)}/run`, {
    method: "POST",
  });
}

export function dashboardSocketUrl(): string {
  const token = typeof window === "undefined" ? null : window.sessionStorage.getItem("stocknify.session.token");
  const wsBase = process.env.NEXT_PUBLIC_WS_BASE_URL ?? "ws://127.0.0.1:8000/api/v1";
  const url = new URL(`${wsBase.replace(/\/$/, "")}/ws/dashboard`);
  if (token) {
    url.searchParams.set("token", token);
  }
  return url.toString();
}
