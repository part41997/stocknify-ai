"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getResearchJob, startResearchJob } from "@/services/research";
import type { ResearchJob, ResearchReport } from "@/types/api";

const TERMINAL = new Set(["COMPLETED", "PARTIAL", "FAILED"]);

function formatCoverage(coverage: Record<string, string> | null | undefined) {
  if (!coverage) {
    return [];
  }
  return Object.entries(coverage);
}

export function ResearchWorkspace({
  symbol,
  exchange = "NSE",
}: {
  symbol: string;
  exchange?: string;
}) {
  const [job, setJob] = useState<ResearchJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function poll(jobId: string) {
      const next = await getResearchJob(jobId);
      if (cancelled) {
        return;
      }
      setJob(next);
      if (!TERMINAL.has(next.status)) {
        timer = window.setTimeout(() => {
          void poll(jobId);
        }, 1200);
      }
    }

    async function start() {
      try {
        const created = await startResearchJob(symbol, exchange);
        if (cancelled) {
          return;
        }
        setJob(created);
        await poll(created.id);
      } catch (caught) {
        if (!cancelled) {
          setError(caught instanceof Error ? caught.message : "Research job failed to start");
        }
      }
    }

    void start();
    return () => {
      cancelled = true;
      if (timer) {
        window.clearTimeout(timer);
      }
    };
  }, [symbol, exchange]);

  const report = job?.report ?? null;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{symbol.toUpperCase()}</h1>
        <p className="text-muted-foreground">
          Coordinated research across market data, financials, news, social discussion, technicals,
          and model predictions.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Research job</CardTitle>
          <CardDescription>
            Status moves through PENDING, RUNNING, COMPLETED, PARTIAL, or FAILED. One unavailable
            source does not stop the rest of the workflow.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {error ? <p className="text-muted-foreground">{error}</p> : null}
          {job ? (
            <>
              <div className="flex items-center gap-2">
                <Badge>{job.status}</Badge>
                {job.current_step ? <span className="text-muted-foreground">{job.current_step}</span> : null}
              </div>
              {job.persisted === false && TERMINAL.has(job.status) ? (
                <p className="text-muted-foreground">Results were not saved because PostgreSQL is unavailable.</p>
              ) : null}
            </>
          ) : (
            <p className="text-muted-foreground">Starting research…</p>
          )}
        </CardContent>
      </Card>

      {report ? <ResearchReportView report={report} job={job} /> : null}
    </div>
  );
}

function ResearchReportView({ report, job }: { report: ResearchReport; job: ResearchJob | null }) {
  const coverage = formatCoverage(report.coverage ?? job?.coverage);
  const predictions = report.predictions;

  return (
    <div className="space-y-4">
      {(report.warnings ?? []).length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Warnings</CardTitle>
            <CardDescription>Critical gaps stay visible. Missing values are not invented.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {(report.warnings ?? []).map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Research coverage</CardTitle>
            <CardDescription>Each agent is reported independently.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {coverage.map(([name, status]) => (
              <div key={name} className="flex items-center justify-between gap-3">
                <span className="capitalize">{name.replaceAll("_", " ")}</span>
                <Badge variant="secondary">{status}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Data freshness</CardTitle>
            <CardDescription>Latest timestamps from collected sources.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>Market data: {String(report.freshness?.market_data?.latest_daily_at ?? "unavailable")}</p>
            <p>News collected: {String(report.freshness?.news?.generated_at ?? "unavailable")}</p>
            <p>Technicals as of: {String(report.freshness?.technical?.as_of ?? "unavailable")}</p>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <PredictionCard title="Intraday prediction" result={predictions?.intraday} />
        <PredictionCard title="Swing prediction" result={predictions?.swing} />
      </div>

      <ExplanationCard title="News summary" text={report.explanations?.news_summary?.text} />
      <ExplanationCard title="Financial changes" text={report.explanations?.financial_changes?.text} />
      <ExplanationCard title="Technical signals" text={report.explanations?.technical_signals?.text} />
      <ExplanationCard title="Prediction reasoning" text={report.explanations?.prediction_reasoning?.text} />

      <Card>
        <CardHeader>
          <CardTitle>Evidence</CardTitle>
          <CardDescription>Important statements keep their source links where a URL was collected.</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="space-y-2 text-sm">
            {(report.evidence ?? []).map((item, index) => (
              <li key={item.id ?? `${item.statement}-${index}`}>
                <p>{item.statement}</p>
                <p className="text-muted-foreground">
                  {item.source}
                  {item.url ? (
                    <>
                      {" · "}
                      <a href={item.url} className="underline-offset-4 hover:underline" target="_blank" rel="noreferrer">
                        Source
                      </a>
                    </>
                  ) : null}
                </p>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <p className="text-sm text-muted-foreground">{report.disclaimer}</p>
    </div>
  );
}

function PredictionCard({
  title,
  result,
}: {
  title: string;
  result?: { direction?: string; up_probability?: number; down_probability?: number; neutral_probability?: number; status?: string; reason?: string } | null;
}) {
  const hasProbabilities = result?.up_probability !== undefined;
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>Probabilities come only from the trained model.</CardDescription>
      </CardHeader>
      <CardContent className="text-sm">
        {hasProbabilities ? (
          <div className="space-y-2">
            <Badge>{result?.direction}</Badge>
            <p>
              Up {(Number(result?.up_probability) * 100).toFixed(1)}% · Down{" "}
              {(Number(result?.down_probability) * 100).toFixed(1)}% · Neutral{" "}
              {(Number(result?.neutral_probability) * 100).toFixed(1)}%
            </p>
          </div>
        ) : (
          <p className="text-muted-foreground">
            {result?.status ?? "unavailable"}
            {result?.reason ? `: ${result.reason}` : ""}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function ExplanationCard({ title, text }: { title: string; text?: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">{text ?? "No explanation is available."}</CardContent>
    </Card>
  );
}
