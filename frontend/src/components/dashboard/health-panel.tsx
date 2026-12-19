"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getHealth } from "@/services/health";
import type { HealthResponse } from "@/types/api";

export function HealthPanel() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Unable to reach the API");
      });
  }, []);

  return (
    <Card>
      <CardHeader>
        <CardTitle>System status</CardTitle>
        <CardDescription>Live check against the FastAPI health endpoint.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {error ? <p className="text-sm text-destructive">{error}</p> : null}
        {!health && !error ? <p className="text-sm text-muted-foreground">Checking API…</p> : null}
        {health ? (
          <>
            <div className="flex items-center gap-2">
              <Badge variant={health.status === "ok" ? "default" : "secondary"}>{health.status}</Badge>
              <span className="text-sm text-muted-foreground">
                {health.app} · {health.environment} · v{health.version}
              </span>
            </div>
            <ul className="space-y-2 text-sm">
              {health.components.map((component) => (
                <li key={component.name} className="flex items-center justify-between gap-4">
                  <span className="capitalize">{component.name}</span>
                  <span className="text-muted-foreground">{component.status}</span>
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </CardContent>
    </Card>
  );
}
