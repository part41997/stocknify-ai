"use client";

import { AccuracyBars, CalibrationBars, PerformanceLines } from "@/components/charts/metric-charts";
import { ResourceState } from "@/components/states/resource-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatNumber, formatPct, formatProbability } from "@/lib/format";
import { getPredictionPerformance } from "@/services/predictions";
import { getValidationReport, runValidation } from "@/services/validation";
import type { ModelSummary } from "@/types/api";

export default function PerformancePage() {
  const performance = useAsyncResource(() => getPredictionPerformance(), []);
  const validation = useAsyncResource(() => getValidationReport(), []);

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Model Performance</h1>
          <p className="text-sm text-muted-foreground">
            Horizon-complete evaluations, calibration, and historical strategy returns after costs.
          </p>
        </div>
        <Button
          variant="outline"
          onClick={async () => {
            await runValidation();
            validation.reload();
            performance.reload();
          }}
        >
          Evaluate finished predictions
        </Button>
      </div>
      <ResourceState
        loading={performance.loading}
        error={performance.error}
        data={performance.data}
        onRetry={performance.reload}
      >
        {(data) => (
          <div className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>Tracking</CardTitle>
                <CardDescription>{data.disclaimer}</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2">
                <Metric label="Tracked predictions" value={String(data.tracked_predictions)} />
                <Metric label="Database" value={data.database ?? "ok"} />
              </CardContent>
            </Card>
            <div className="grid gap-4 xl:grid-cols-2">
              <ModelCard title="Intraday model" model={data.models?.intraday} />
              <ModelCard title="Swing model" model={data.models?.swing} />
            </div>
          </div>
        )}
      </ResourceState>

      <ResourceState loading={validation.loading} error={validation.error} data={validation.data} onRetry={validation.reload}>
        {(data) => (
          <div className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>Live evaluation</CardTitle>
                <CardDescription>
                  Predictions are scored only after the intraday close or five trading sessions. Models are not retrained from these results.
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Metric label="Evaluated" value={String(data.summary.evaluated)} />
                <Metric label="Coverage" value={formatProbability(data.summary.coverage)} />
                <Metric label="Directional accuracy" value={formatProbability(data.summary.overall_accuracy)} />
                <Metric label="Brier score" value={formatNumber(data.summary.brier, 3)} />
                <Metric label="UP accuracy" value={formatProbability(data.summary.class_accuracy.UP)} />
                <Metric label="DOWN accuracy" value={formatProbability(data.summary.class_accuracy.DOWN)} />
                <Metric label="NEUTRAL accuracy" value={formatProbability(data.summary.class_accuracy.NEUTRAL)} />
                <Metric label="Macro precision / recall" value={`${formatProbability(data.summary.precision.macro)} / ${formatProbability(data.summary.recall.macro)}`} />
              </CardContent>
            </Card>

            {data.deterioration.deteriorated ? (
              <Card>
                <CardHeader>
                  <CardTitle>Model deterioration</CardTitle>
                  <CardDescription>
                    Recent accuracy or Brier score moved beyond the watch threshold. Retraining stays manual.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Badge variant="destructive">WATCH</Badge>
                </CardContent>
              </Card>
            ) : null}

            <div className="grid gap-4 xl:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Accuracy by direction</CardTitle>
                  <CardDescription>UP, DOWN, and NEUTRAL hit rates from finished horizons.</CardDescription>
                </CardHeader>
                <CardContent>
                  <AccuracyBars
                    items={[
                      { label: "Overall", value: data.summary.overall_accuracy },
                      { label: "UP", value: data.summary.class_accuracy.UP },
                      { label: "DOWN", value: data.summary.class_accuracy.DOWN },
                      { label: "NEUTRAL", value: data.summary.class_accuracy.NEUTRAL },
                    ]}
                  />
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Calibration</CardTitle>
                  <CardDescription>Accuracy versus mean confidence in each probability bucket.</CardDescription>
                </CardHeader>
                <CardContent>
                  <CalibrationBars buckets={data.summary.calibration} />
                </CardContent>
              </Card>
            </div>

            <Card>
              <CardHeader>
                <CardTitle>Historical performance</CardTitle>
                <CardDescription>
                  Simulated strategy returns after transaction costs and slippage, compared with buy-and-hold and momentum.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <Metric label="Strategy net return" value={formatPct(data.summary.strategy.net_return)} />
                  <Metric label="Buy and hold" value={formatPct(data.summary.strategy.buy_hold_return)} />
                  <Metric label="Momentum" value={formatPct(data.summary.strategy.momentum_return)} />
                </div>
                <PerformanceLines
                  points={(data.summary.equity_curve ?? []).map((point) => ({
                    label: point.evaluated_at ?? "",
                    strategy: point.strategy,
                    buy_hold: point.buy_hold,
                    momentum: point.momentum,
                  }))}
                />
              </CardContent>
            </Card>

            <div className="grid gap-4 xl:grid-cols-3">
              <GroupCard title="By stock" rows={data.summary.by_stock} />
              <GroupCard title="By sector" rows={data.summary.by_sector} />
              <GroupCard title="By market condition" rows={data.summary.by_market_condition} />
            </div>

            <div className="grid gap-4 xl:grid-cols-2">
              <PeriodCard title="Weekly reports" rows={data.weekly} />
              <PeriodCard title="Monthly reports" rows={data.monthly} />
            </div>
          </div>
        )}
      </ResourceState>
    </div>
  );
}

function ModelCard({ title, model }: { title: string; model?: ModelSummary }) {
  const metrics = model?.metrics?.xgboost;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>
          {model?.status ?? "unavailable"}
          {model?.version ? ` · version ${model.version}` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-2">
        <Metric label="Accuracy" value={formatProbability(metrics?.accuracy)} />
        <Metric label="F1" value={formatNumber(metrics?.f1, 3)} />
        <Metric label="Brier" value={formatNumber(metrics?.brier, 3)} />
        <Metric label="Backtest hit rate" value={formatProbability(model?.backtest?.hit_rate)} />
      </CardContent>
    </Card>
  );
}

function GroupCard({
  title,
  rows,
}: {
  title: string;
  rows: Record<string, { count: number; accuracy: number; net_return: number }>;
}) {
  const entries = Object.entries(rows);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {entries.length === 0 ? (
          <p className="text-sm text-muted-foreground">No evaluated groups yet.</p>
        ) : (
          <ul className="space-y-2 text-sm">
            {entries.map(([name, row]) => (
              <li key={name} className="flex items-center justify-between rounded-md border px-3 py-2">
                <span>{name}</span>
                <span className="text-muted-foreground">
                  {formatProbability(row.accuracy)} · {row.count}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function PeriodCard({ title, rows }: { title: string; rows: Array<{ period: string; overall_accuracy: number | null; evaluated: number; brier: number | null }> }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No finished evaluations in this period yet.</p>
        ) : (
          <ul className="space-y-2 text-sm">
            {rows.map((row) => (
              <li key={row.period} className="flex items-center justify-between rounded-md border px-3 py-2">
                <span>{row.period}</span>
                <span className="text-muted-foreground">
                  {formatProbability(row.overall_accuracy)} · Brier {formatNumber(row.brier, 3)} · {row.evaluated}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border px-3 py-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="tabular text-lg font-semibold">{value}</p>
    </div>
  );
}
