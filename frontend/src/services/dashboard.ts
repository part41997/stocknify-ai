import { apiRequest } from "@/lib/api/client";
import { useDemoFixtures } from "@/lib/demo";
import { DEMO_DASHBOARD } from "@/lib/fixtures/demo";
import type { DashboardSnapshot } from "@/types/api";

export function getDashboardSnapshot(): Promise<DashboardSnapshot> {
  if (useDemoFixtures()) {
    return Promise.resolve(DEMO_DASHBOARD);
  }
  return apiRequest<DashboardSnapshot>("/dashboard");
}
