"use client";

import Link from "next/link";

import { ResourceState } from "@/components/states/resource-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatProbability, formatTimestamp } from "@/lib/format";
import { getPredictionHistory } from "@/services/predictions";

export default function HistoryPage() {
  const history = useAsyncResource(() => getPredictionHistory(), []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Prediction History</h1>
        <p className="text-sm text-muted-foreground">Recorded model runs from PostgreSQL, research jobs, or monitoring.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Recent predictions</CardTitle>
          <CardDescription>
            {history.data?.database === "unavailable"
              ? "PostgreSQL is unavailable, so history falls back to research jobs and the monitoring store."
              : "Newest predictions first."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ResourceState
            loading={history.loading}
            error={history.error}
            data={history.data}
            onRetry={history.reload}
            isEmpty={(data) => data.items.length === 0}
            empty={{ title: "No prediction history yet", detail: "Run a prediction or research job to record one." }}
          >
            {(data) => (
              <div className="overflow-x-auto">
                <table className="min-w-full text-left text-sm">
                  <thead className="text-xs uppercase tracking-wide text-muted-foreground">
                    <tr>
                      <th className="px-2 py-2">Symbol</th>
                      <th className="px-2 py-2">Horizon</th>
                      <th className="px-2 py-2">Direction</th>
                      <th className="px-2 py-2">UP / DOWN / NEUTRAL</th>
                      <th className="px-2 py-2">Model</th>
                      <th className="px-2 py-2">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr key={item.id} className="border-t">
                        <td className="px-2 py-2">
                          <Link href={`/research/${item.symbol}?exchange=${item.exchange ?? "NSE"}`} className="hover:underline">
                            {item.symbol}
                          </Link>
                        </td>
                        <td className="px-2 py-2">{item.horizon}</td>
                        <td className="px-2 py-2">{item.direction}</td>
                        <td className="tabular px-2 py-2">
                          {formatProbability(item.up_probability ?? undefined)} /{" "}
                          {formatProbability(item.down_probability ?? undefined)} /{" "}
                          {formatProbability(item.neutral_probability ?? undefined)}
                        </td>
                        <td className="px-2 py-2">{item.model_version ?? "—"}</td>
                        <td className="px-2 py-2">{formatTimestamp(item.predicted_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </ResourceState>
        </CardContent>
      </Card>
    </div>
  );
}
