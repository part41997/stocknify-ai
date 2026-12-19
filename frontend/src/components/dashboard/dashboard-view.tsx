"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { IndexCard } from "@/components/market/index-card";
import { StockSearchForm } from "@/components/search/stock-search-form";
import { EmptyState } from "@/components/states/empty-state";
import { ResourceState } from "@/components/states/resource-state";
import { StaleBanner } from "@/components/states/stale-banner";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDashboardSocket } from "@/hooks/use-dashboard-socket";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatPct, formatPrice, formatProbability, formatTimestamp, isStaleTimestamp } from "@/lib/format";
import { getDashboardSnapshot } from "@/services/dashboard";
import { getMarketOverview } from "@/services/market";
import { getPredictionHistory, getPredictionPerformance } from "@/services/predictions";
import { getLatestReports } from "@/services/research";
import { getSchedulerStatus } from "@/services/scheduler";
import { getWatchlist } from "@/services/watchlist";
import type { PredictionHistoryItem, RankedStock } from "@/types/api";

export function DashboardView() {
  const overview = useAsyncResource(() => getMarketOverview(), []);
  const snapshot = useAsyncResource(() => getDashboardSnapshot(), []);
  const watchlist = useAsyncResource(() => getWatchlist(), []);
  const reports = useAsyncResource(() => getLatestReports(), []);
  const history = useAsyncResource(() => getPredictionHistory(), []);
  const performance = useAsyncResource(() => getPredictionPerformance(), []);
  const scheduler = useAsyncResource(() => getSchedulerStatus(), []);
  const reloadLive = () => {
    overview.reload();
    snapshot.reload();
    watchlist.reload();
    history.reload();
    scheduler.reload();
  };
  const socket = useDashboardSocket(reloadLive);

  const [mounted, setMounted] = useState(false);
  useEffect(() => {
    setMounted(true);
  }, []);
  const niftyStale = Boolean(mounted && overview.data && isStaleTimestamp(overview.data.nifty50.last_timestamp));
  const bankStale = Boolean(mounted && overview.data && isStaleTimestamp(overview.data.banknifty.last_timestamp));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.2em] text-muted-foreground">Personal desk</p>
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        </div>
        <p className="text-sm text-muted-foreground">
          Delayed Yahoo Finance figures. Socket {socket.connected ? "connected" : "reconnecting"}.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Market monitoring</CardTitle>
          <CardDescription>
            Watchlist jobs run on NSE trading days. Yahoo candles are delayed and labeled delayed or stale.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <ResourceState loading={scheduler.loading} error={scheduler.error} data={scheduler.data} onRetry={scheduler.reload}>
            {(data) => (
              <>
                <div className="flex flex-wrap gap-2">
                  <Badge variant={data.monitoring_active ? "default" : "secondary"}>
                    {data.monitoring_active ? "MONITORING" : "IDLE"}
                  </Badge>
                  <Badge variant="secondary">{(data.data_label || "delayed").toUpperCase()}</Badge>
                  <Badge variant="outline">{data.market_status.status.toUpperCase()}</Badge>
                </div>
                {Object.keys(data.watch_snapshots).length === 0 ? (
                  <p className="text-sm text-muted-foreground">No watchlist price snapshots yet.</p>
                ) : (
                  <ul className="grid gap-2 md:grid-cols-2">
                    {Object.entries(data.watch_snapshots).map(([symbol, row]) => (
                      <li key={symbol} className="rounded-md border px-3 py-2 text-sm">
                        <p className="font-medium">{symbol}</p>
                        <p>
                          {formatPrice(row.last_price)} · {(row.data_label ?? "delayed").toUpperCase()}
                        </p>
                        <p className="text-xs text-muted-foreground">{formatTimestamp(row.latest_timestamp)}</p>
                      </li>
                    ))}
                  </ul>
                )}
                {data.alerts.length > 0 ? (
                  <ul className="space-y-2">
                    {data.alerts.slice(0, 3).map((alert) => (
                      <li key={alert.id} className="text-sm">
                        {alert.symbol} {alert.horizon}: {alert.previous_direction} → {alert.direction}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </>
            )}
          </ResourceState>
        </CardContent>
      </Card>

      {niftyStale || bankStale ? (
        <StaleBanner
          timestamp={overview.data?.nifty50.last_timestamp}
          detail="Index quotes are using the latest complete daily bars, which may lag the current session."
        />
      ) : null}

      <section className="grid gap-4 md:grid-cols-3">
        <ResourceState loading={overview.loading} error={overview.error} data={overview.data} onRetry={overview.reload}>
          {(data) => <IndexCard title="NIFTY 50" quote={data.nifty50} />}
        </ResourceState>
        <ResourceState loading={overview.loading} error={overview.error} data={overview.data} onRetry={overview.reload}>
          {(data) => <IndexCard title="BANKNIFTY" quote={data.banknifty} />}
        </ResourceState>
        <ResourceState loading={overview.loading} error={overview.error} data={overview.data} onRetry={overview.reload}>
          {(data) => (
            <Card>
              <CardHeader>
                <CardTitle>Market status</CardTitle>
                <CardDescription>{data.market_status.detail}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <Badge variant={data.market_status.is_open ? "default" : "secondary"}>
                  {data.market_status.status.toUpperCase()}
                </Badge>
                <p className="text-sm text-muted-foreground">
                  {data.market_status.exchange} · {data.market_status.session_open}–{data.market_status.session_close} IST
                </p>
                <p className="text-xs text-muted-foreground">{formatTimestamp(data.market_status.as_of)}</p>
              </CardContent>
            </Card>
          )}
        </ResourceState>
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Search stock</CardTitle>
          <CardDescription>Open a research workspace from a live NSE/BSE lookup.</CardDescription>
        </CardHeader>
        <CardContent>
          <StockSearchForm compact />
        </CardContent>
      </Card>

      <section className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Top bullish stocks</CardTitle>
            <CardDescription>Highest technical scores from the NSE scan universe.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={snapshot.loading}
              error={snapshot.error}
              data={snapshot.data}
              onRetry={snapshot.reload}
              isEmpty={(data) => data.top_bullish.length === 0}
              empty={{ title: "No bullish scan results", detail: "The scan universe did not return usable technical scores." }}
              loadingLabel="Scanning technical scores…"
            >
              {(data) => (
                <>
                  <RankedList rows={data.top_bullish} />
                  {data.scan_errors.length > 0 ? (
                    <p className="mt-3 text-xs text-muted-foreground">
                      {data.scan_errors.length} scan symbols were skipped because technical scores were unavailable.
                    </p>
                  ) : null}
                </>
              )}
            </ResourceState>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Top bearish stocks</CardTitle>
            <CardDescription>Lowest technical scores from the NSE scan universe.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={snapshot.loading}
              error={snapshot.error}
              data={snapshot.data}
              onRetry={snapshot.reload}
              isEmpty={(data) => data.top_bearish.length === 0}
              empty={{ title: "No bearish scan results", detail: "The scan universe did not return usable technical scores." }}
              loadingLabel="Scanning technical scores…"
            >
              {(data) => <RankedList rows={data.top_bearish} />}
            </ResourceState>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Latest research reports</CardTitle>
            <CardDescription>Completed orchestrator reports from this backend process.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={reports.loading}
              error={reports.error}
              data={reports.data}
              onRetry={reports.reload}
              isEmpty={(data) => data.items.length === 0}
              empty={{ title: "No research reports yet", detail: "Run stock research to populate this list." }}
            >
              {(data) => (
                <ul className="space-y-3">
                  {data.items.map((item) => (
                    <li key={item.job_id ?? `${item.symbol}-${item.generated_at}`} className="rounded-md border px-3 py-2">
                      <Link href={`/research/${item.symbol}?exchange=${item.exchange ?? "NSE"}`} className="font-medium hover:underline">
                        {item.symbol} · {item.exchange}
                      </Link>
                      <p className="text-xs text-muted-foreground">{formatTimestamp(item.generated_at)}</p>
                      <p className="mt-1 text-sm text-muted-foreground">{item.summary ?? "Summary unavailable."}</p>
                    </li>
                  ))}
                </ul>
              )}
            </ResourceState>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Watchlist</CardTitle>
            <CardDescription>Personal symbols stored by the backend watchlist service.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={watchlist.loading}
              error={watchlist.error}
              data={watchlist.data}
              onRetry={watchlist.reload}
              isEmpty={(data) => data.items.length === 0}
              empty={{ title: "Watchlist is empty", detail: "Add symbols from the Watchlist page." }}
            >
              {(data) => (
                <ul className="space-y-2">
                  {data.items.map((item) => (
                    <li key={`${item.exchange}-${item.symbol}`}>
                      <Link href={`/research/${item.symbol}?exchange=${item.exchange}`} className="hover:underline">
                        {item.symbol} · {item.exchange} · {item.name ?? item.symbol}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </ResourceState>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <PredictionList
          title="Intraday predictions"
          loading={history.loading}
          error={history.error}
          onRetry={history.reload}
          items={(history.data?.items ?? []).filter((item) => item.horizon === "intraday")}
        />
        <PredictionList
          title="Swing predictions"
          loading={history.loading}
          error={history.error}
          onRetry={history.reload}
          items={(history.data?.items ?? []).filter((item) => item.horizon === "swing")}
        />
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Prediction accuracy</CardTitle>
          <CardDescription>Tracked outcomes and trained-model test metrics from the backend.</CardDescription>
        </CardHeader>
        <CardContent>
          <ResourceState
            loading={performance.loading}
            error={performance.error}
            data={performance.data}
            onRetry={performance.reload}
          >
            {(data) => (
              <div className="grid gap-4 md:grid-cols-3">
                <Metric label="Tracked predictions" value={String(data.tracked_predictions)} />
                <Metric
                  label="Intraday accuracy"
                  value={formatProbability(data.models?.intraday?.metrics?.xgboost?.accuracy)}
                />
                <Metric label="Swing accuracy" value={formatProbability(data.models?.swing?.metrics?.xgboost?.accuracy)} />
                {data.database === "unavailable" ? (
                  <p className="md:col-span-3 text-sm text-muted-foreground">
                    Outcome tracking is unavailable because PostgreSQL is offline. Model test metrics still come from trained artifacts.
                  </p>
                ) : null}
              </div>
            )}
          </ResourceState>
        </CardContent>
      </Card>
    </div>
  );
}

function RankedList({ rows }: { rows: RankedStock[] }) {
  return (
    <ul className="space-y-2">
      {rows.map((row) => (
        <li key={row.symbol} className="flex items-center justify-between gap-3 rounded-md border px-3 py-2">
          <Link href={`/research/${row.symbol}?exchange=${row.exchange}`} className="font-medium hover:underline">
            {row.symbol}
            <span className="ml-2 text-sm font-normal text-muted-foreground">{row.name}</span>
          </Link>
          <div className="text-right text-sm">
            <p className="tabular">{formatPrice(row.last_price)}</p>
            <p className="text-muted-foreground">Score {row.technical_score ?? "—"} · {formatPct(row.change_pct)}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}

function PredictionList({
  title,
  loading,
  error,
  onRetry,
  items,
}: {
  title: string;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  items: PredictionHistoryItem[];
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>Stored or research-job predictions. Empty until a model run is recorded.</CardDescription>
      </CardHeader>
      <CardContent>
        <ResourceState
          loading={loading}
          error={error}
          data={items}
          onRetry={onRetry}
          isEmpty={(rows) => rows.length === 0}
          empty={{ title: `No ${title.toLowerCase()} yet`, detail: "Run a prediction or research job to record one." }}
        >
          {(rows) => (
            <ul className="space-y-2">
              {rows.slice(0, 8).map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 rounded-md border px-3 py-2 text-sm">
                  <Link href={`/research/${item.symbol}?exchange=${item.exchange ?? "NSE"}`} className="font-medium hover:underline">
                    {item.symbol}
                  </Link>
                  <span>
                    {item.direction} · {formatProbability(item.up_probability ?? undefined)} /{" "}
                    {formatProbability(item.down_probability ?? undefined)} /{" "}
                    {formatProbability(item.neutral_probability ?? undefined)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </ResourceState>
      </CardContent>
    </Card>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border px-3 py-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="tabular text-xl font-semibold">{value}</p>
    </div>
  );
}

export function DashboardEmptyFallback() {
  return <EmptyState title="Dashboard unavailable" />;
}
