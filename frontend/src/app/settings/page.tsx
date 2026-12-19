"use client";

import { HealthPanel } from "@/components/dashboard/health-panel";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDemoFixtures } from "@/lib/demo";

export default function SettingsPage() {
  const demo = useDemoFixtures();
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api/v1";

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">Local desk configuration and service health.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Environment</CardTitle>
          <CardDescription>These values come from the frontend environment. Demo fixtures stay off unless explicitly enabled.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <p>
            API base URL: <span className="font-medium">{apiBase}</span>
          </p>
          <p>
            Demo fixtures: <span className="font-medium">{demo ? "enabled — UI development only" : "disabled"}</span>
          </p>
          <p>
            Automatic trading: <span className="font-medium">disabled</span>
          </p>
          <p className="text-muted-foreground">
            Yahoo Finance is an unofficial data interface. Quotes and candles are not guaranteed to be real-time, complete,
            or error-free. Model estimates are not investment advice. Paid API keys are not required.
          </p>
        </CardContent>
      </Card>
      <HealthPanel />
    </div>
  );
}
