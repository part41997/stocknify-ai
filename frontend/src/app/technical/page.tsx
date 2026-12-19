"use client";

import { useState } from "react";

import { SymbolToolbar } from "@/components/forms/symbol-toolbar";
import { EmptyState } from "@/components/states/empty-state";
import { ResourceState } from "@/components/states/resource-state";
import { StaleBanner } from "@/components/states/stale-banner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatNumber, formatSignal, formatTimestamp, isStaleTimestamp } from "@/lib/format";
import { getTechnicalAnalysis } from "@/services/technical";

export default function TechnicalPage() {
  const [symbol, setSymbol] = useState<string | null>(null);
  const [exchange, setExchange] = useState<"NSE" | "BSE">("NSE");
  const [interval, setInterval] = useState("1d");
  const technical = useAsyncResource(
    () => (symbol ? getTechnicalAnalysis(symbol, exchange, interval) : Promise.resolve(null)),
    [symbol, exchange, interval],
  );

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Technical Analysis</h1>
        <p className="text-sm text-muted-foreground">Indicator snapshots from complete OHLCV candles.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Load indicators</CardTitle>
          <CardDescription>Supported intervals: 1d, 15m, and 5m.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <SymbolToolbar
            actionLabel="Analyse"
            pending={Boolean(symbol) && technical.loading}
            onSubmit={(next, nextExchange) => {
              setSymbol(next);
              setExchange(nextExchange);
            }}
          />
          <select
            value={interval}
            onChange={(event) => setInterval(event.target.value)}
            className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
            aria-label="Interval"
          >
            <option value="1d">Daily</option>
            <option value="15m">15 minute</option>
            <option value="5m">5 minute</option>
          </select>
        </CardContent>
      </Card>

      {!symbol ? (
        <EmptyState title="No symbol selected" detail="Enter a symbol to calculate technical indicators." />
      ) : (
        <ResourceState
          loading={technical.loading}
          error={technical.error}
          data={technical.data}
          onRetry={technical.reload}
        >
          {(data) =>
            !data || data.status !== "ok" ? (
              <EmptyState title="Technical analysis unavailable" detail={data?.status} />
            ) : (
              <div className="space-y-4">
                {isStaleTimestamp(data.as_of) ? <StaleBanner timestamp={data.as_of} /> : null}
                <Card>
                  <CardHeader>
                    <CardTitle>
                      {data.symbol} · score {data.technical_score ?? "—"}
                    </CardTitle>
                    <CardDescription>As of {formatTimestamp(data.as_of)}</CardDescription>
                  </CardHeader>
                  <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {Object.entries(data.indicators ?? {}).map(([name, value]) => (
                      <div key={name} className="rounded-md border px-3 py-2">
                        <p className="text-xs capitalize text-muted-foreground">{name.replaceAll("_", " ")}</p>
                        <p className="tabular font-medium">{formatNumber(value, 2)}</p>
                      </div>
                    ))}
                  </CardContent>
                </Card>
                <div className="grid gap-4 md:grid-cols-2">
                  <SignalCard title="Bullish signals" items={(data.bullish_signals ?? []).map(formatSignal)} />
                  <SignalCard title="Bearish signals" items={(data.bearish_signals ?? []).map(formatSignal)} />
                </div>
                <SignalCard title="Supporting evidence" items={data.supporting_evidence ?? []} />
              </div>
            )
          }
        </ResourceState>
      )}
    </div>
  );
}

function SignalCard({ title, items }: { title: string; items: string[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <EmptyState title={`No ${title.toLowerCase()}`} />
        ) : (
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
