"use client";

import { ResourceState } from "@/components/states/resource-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatPrice, formatTimestamp } from "@/lib/format";
import { getSchedulerStatus, runSchedulerJob } from "@/services/scheduler";

export default function SchedulerPage() {
  const scheduler = useAsyncResource(() => getSchedulerStatus(), []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Scheduler</h1>
          <p className="text-sm text-muted-foreground">
            Asia/Kolkata jobs, trading-day checks, monitoring logs, and delayed Yahoo snapshots.
          </p>
        </div>
        <Button variant="outline" onClick={scheduler.reload}>
          Refresh
        </Button>
      </div>

      <ResourceState loading={scheduler.loading} error={scheduler.error} data={scheduler.data} onRetry={scheduler.reload}>
        {(data) => (
          <>
            <section className="grid gap-4 md:grid-cols-4">
              <Metric label="Scheduler" value={data.enabled ? "Running" : "Stopped"} />
              <Metric label="Timezone" value={data.timezone} />
              <Metric label="Market" value={data.market_status.status.toUpperCase()} />
              <Metric label="Data" value={(data.data_label || "delayed").toUpperCase()} />
            </section>

            <Card>
              <CardHeader>
                <CardTitle>Market calendar</CardTitle>
                <CardDescription>{data.market_status.detail}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <p>
                  Session {data.market_status.session_open}–{data.market_status.session_close} IST · Next trading day{" "}
                  {data.market_status.next_trading_day ?? "—"}
                </p>
                <p className="text-muted-foreground">
                  Monitoring {data.monitoring_active ? "active" : "idle"} · Yahoo feed labeled {data.data_label}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Scheduled jobs</CardTitle>
                <CardDescription>Each job uses a stable ID, one instance, and coalesced misfires.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-left text-sm">
                    <thead className="text-muted-foreground">
                      <tr>
                        <th className="py-2 pr-3 font-medium">Job</th>
                        <th className="py-2 pr-3 font-medium">Schedule</th>
                        <th className="py-2 pr-3 font-medium">Next run</th>
                        <th className="py-2 pr-3 font-medium">Last status</th>
                        <th className="py-2 font-medium">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.jobs.map((job) => (
                        <tr key={job.id} className="border-t">
                          <td className="py-2 pr-3">
                            <p className="font-medium">{job.name}</p>
                            <p className="text-xs text-muted-foreground">{job.id}</p>
                          </td>
                          <td className="py-2 pr-3 tabular">{job.cron_expression}</td>
                          <td className="py-2 pr-3">{formatTimestamp(job.next_run_at)}</td>
                          <td className="py-2 pr-3">
                            <Badge variant={job.last_status === "failed" ? "destructive" : "secondary"}>
                              {(job.last_status ?? "pending").toUpperCase()}
                            </Badge>
                            {job.last_reason ? <p className="mt-1 text-xs text-muted-foreground">{job.last_reason}</p> : null}
                          </td>
                          <td className="py-2">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={async () => {
                                await runSchedulerJob(job.id);
                                scheduler.reload();
                              }}
                            >
                              Run
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>

            <section className="grid gap-4 xl:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Watchlist snapshots</CardTitle>
                  <CardDescription>Latest available 5-minute candles. Delayed feeds stay labeled delayed or stale.</CardDescription>
                </CardHeader>
                <CardContent>
                  {Object.keys(data.watch_snapshots).length === 0 ? (
                    <p className="text-sm text-muted-foreground">No watchlist snapshots yet.</p>
                  ) : (
                    <ul className="space-y-2">
                      {Object.entries(data.watch_snapshots).map(([symbol, snapshot]) => (
                        <li key={symbol} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
                          <span className="font-medium">{symbol}</span>
                          <span>
                            {formatPrice(snapshot.last_price)} · {(snapshot.data_label ?? "delayed").toUpperCase()} ·{" "}
                            {formatTimestamp(snapshot.latest_timestamp)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Provider health</CardTitle>
                  <CardDescription>Last recorded status for market, news, social, and Ollama providers.</CardDescription>
                </CardHeader>
                <CardContent>
                  {Object.keys(data.provider_health).length === 0 ? (
                    <p className="text-sm text-muted-foreground">Provider health is recorded after the first monitoring job.</p>
                  ) : (
                    <ul className="space-y-2">
                      {Object.entries(data.provider_health).map(([name, health]) => (
                        <li key={name} className="rounded-md border px-3 py-2 text-sm">
                          <div className="flex items-center justify-between">
                            <span className="font-medium">{name}</span>
                            <Badge variant="secondary">{(health.status ?? "unknown").toUpperCase()}</Badge>
                          </div>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {(health.data_label ?? "delayed").toUpperCase()} · {formatTimestamp(health.last_success_at)}
                          </p>
                          {health.last_error ? <p className="mt-1 text-xs text-primary">{health.last_error}</p> : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </section>

            <section className="grid gap-4 xl:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Prediction alerts</CardTitle>
                  <CardDescription>Generated when direction changes or a probability moves by 8 points or more.</CardDescription>
                </CardHeader>
                <CardContent>
                  {data.alerts.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No material prediction changes recorded.</p>
                  ) : (
                    <ul className="space-y-2">
                      {data.alerts.map((alert) => (
                        <li key={alert.id} className="rounded-md border px-3 py-2 text-sm">
                          <p className="font-medium">
                            {alert.symbol} · {alert.horizon} · {alert.previous_direction} → {alert.direction}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {(alert.reasons ?? []).join(", ")} · {formatTimestamp(alert.at)}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Monitoring logs</CardTitle>
                  <CardDescription>Job starts, skips, recoveries, and provider events.</CardDescription>
                </CardHeader>
                <CardContent>
                  {data.logs.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No monitoring logs yet.</p>
                  ) : (
                    <ul className="max-h-96 space-y-2 overflow-y-auto">
                      {data.logs.map((entry) => (
                        <li key={entry.id} className="rounded-md border px-3 py-2 text-sm">
                          <p className="font-medium">{entry.event}</p>
                          <p className="text-xs text-muted-foreground">
                            {entry.job_key ?? entry.symbol ?? "monitor"} · {formatTimestamp(entry.at)}
                            {entry.reason ? ` · ${entry.reason}` : ""}
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </section>
          </>
        )}
      </ResourceState>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
        <CardTitle>{value}</CardTitle>
      </CardHeader>
    </Card>
  );
}
