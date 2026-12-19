"use client";

import { useEffect, useMemo, useState } from "react";

import { PriceChart, type CandlePoint } from "@/components/charts/price-chart";
import { mergeHorizon, PredictionCard } from "@/components/predictions/prediction-card";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { LoadingState } from "@/components/states/loading-state";
import { ResourceState } from "@/components/states/resource-state";
import { StaleBanner } from "@/components/states/stale-banner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import {
  formatCrore,
  formatNumber,
  formatPct,
  formatPrice,
  formatSignal,
  formatTimestamp,
  isStaleTimestamp,
  toChartDate,
} from "@/lib/format";
import { getQuarterlyFinancials } from "@/services/financials";
import { getHistory, getQuote } from "@/services/market";
import { getCompanyNews } from "@/services/news";
import { getCombinedPrediction } from "@/services/predictions";
import { getResearchJob, startResearchJob } from "@/services/research";
import { getSocialSentiment } from "@/services/sentiment";
import { getTechnicalAnalysis } from "@/services/technical";
import { addWatchlistItem } from "@/services/watchlist";
import type { FinancialRecord, ResearchJob } from "@/types/api";

const TERMINAL = new Set(["COMPLETED", "PARTIAL", "FAILED"]);

export function StockResearchView({ symbol, exchange = "NSE" }: { symbol: string; exchange?: string }) {
  const quote = useAsyncResource(() => getQuote(symbol, exchange), [symbol, exchange]);
  const history = useAsyncResource(() => getHistory(symbol, exchange), [symbol, exchange]);
  const financials = useAsyncResource(() => getQuarterlyFinancials(symbol, exchange), [symbol, exchange]);
  const technical = useAsyncResource(() => getTechnicalAnalysis(symbol, exchange, "1d"), [symbol, exchange]);
  const news = useAsyncResource(() => getCompanyNews(symbol, exchange), [symbol, exchange]);
  const sentiment = useAsyncResource(() => getSocialSentiment(symbol, exchange), [symbol, exchange]);
  const prediction = useAsyncResource(() => getCombinedPrediction(symbol, exchange), [symbol, exchange]);
  const [job, setJob] = useState<ResearchJob | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const [watchMessage, setWatchMessage] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function poll(jobId: string) {
      const next = await getResearchJob(jobId);
      if (cancelled) return;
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
        if (cancelled) return;
        setJob(created);
        await poll(created.id);
      } catch (caught) {
        if (!cancelled) {
          setJobError(caught instanceof Error ? caught.message : "Research job failed to start");
        }
      }
    }

    const startTimer = window.setTimeout(() => {
      void start();
    }, 0);
    return () => {
      cancelled = true;
      window.clearTimeout(startTimer);
      if (timer) window.clearTimeout(timer);
    };
  }, [symbol, exchange]);

  const candles = useMemo<CandlePoint[]>(() => {
    return (history.data ?? [])
      .map((bar) => ({
        time: toChartDate(bar.timestamp),
        open: Number(bar.open),
        high: Number(bar.high),
        low: Number(bar.low),
        close: Number(bar.close),
      }))
      .filter((bar) => [bar.open, bar.high, bar.low, bar.close].every(Number.isFinite));
  }, [history.data]);

  const report = job?.report ?? null;
  const coverage = report?.coverage ?? job?.coverage ?? null;
  const coverageLabel = coverage
    ? Object.entries(coverage)
        .map(([name, status]) => `${name.replaceAll("_", " ")}: ${status}`)
        .join(" · ")
    : job
      ? `Research job ${job.status}`
      : "Research job starting";
  const reasons = [
    ...(technical.data?.supporting_evidence ?? []),
    ...(technical.data?.bullish_signals ?? []).map(formatSignal),
    ...(technical.data?.bearish_signals ?? []).map(formatSignal),
  ];
  const risks = [
    ...(financials.data?.important_risks ?? []),
    ...(report?.warnings ?? []),
    ...(sentiment.data?.notes ?? []),
  ];
  const records = financialRecords(financials.data);
  const stale = Boolean(
    quote.data && (isStaleTimestamp(quote.data.last_timestamp) || quote.data.intraday_stale),
  );

  async function onWatch() {
    try {
      await addWatchlistItem(symbol, exchange, quote.data?.name ?? symbol);
      setWatchMessage("Added to watchlist.");
    } catch (caught) {
      setWatchMessage(caught instanceof Error ? caught.message : "Unable to update watchlist");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.2em] text-muted-foreground">Stock research</p>
          <h1 className="text-2xl font-semibold tracking-tight">
            {quote.data?.name ?? symbol.toUpperCase()}
          </h1>
          <p className="text-sm text-muted-foreground">
            {symbol.toUpperCase()} · {exchange}
            {quote.data?.sector ? ` · ${quote.data.sector}` : ""}
            {quote.data?.industry ? ` · ${quote.data.industry}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => void onWatch()}>
            Add to watchlist
          </Button>
          {job ? <Badge>{job.status}</Badge> : null}
        </div>
      </div>
      {watchMessage ? <p className="text-sm text-muted-foreground">{watchMessage}</p> : null}
      {stale ? <StaleBanner timestamp={quote.data?.last_timestamp} /> : null}

      <section className="grid gap-4 lg:grid-cols-[1.1fr_1.4fr]">
        <Card>
          <CardHeader>
            <CardTitle>Company profile</CardTitle>
            <CardDescription>Live quote and provider profile fields.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState loading={quote.loading} error={quote.error} data={quote.data} onRetry={quote.reload}>
              {(data) => (
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <Meta label="Last price" value={formatPrice(data.last_price)} />
                  <Meta label="Change" value={`${formatPct(data.change_pct)} · ${formatPrice(data.change)}`} />
                  <Meta label="Open" value={formatPrice(data.open)} />
                  <Meta label="High / Low" value={`${formatPrice(data.high)} / ${formatPrice(data.low)}`} />
                  <Meta label="Volume" value={formatNumber(data.volume, 0)} />
                  <Meta label="As of" value={formatTimestamp(data.last_timestamp)} />
                  <Meta label="Currency" value={data.currency ?? "—"} />
                  <Meta label="Provider symbol" value={data.provider_symbol ?? "—"} />
                </dl>
              )}
            </ResourceState>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Current stock price</CardTitle>
            <CardDescription>Daily candlesticks from complete historical bars.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={history.loading}
              error={history.error}
              data={history.data}
              onRetry={history.reload}
              isEmpty={(rows) => rows.length === 0}
              empty={{ title: "No candles available", detail: "The provider did not return complete daily bars." }}
            >
              {() => <PriceChart data={candles} />}
            </ResourceState>
          </CardContent>
        </Card>
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Quarterly financial comparison</CardTitle>
          <CardDescription>
            {financials.data?.statement_type_used
              ? `${financials.data.statement_type_used} filings. Missing values stay blank.`
              : "Standalone and consolidated results are kept separate."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ResourceState
            loading={financials.loading}
            error={financials.error}
            data={financials.data}
            onRetry={financials.reload}
            isEmpty={() => records.length === 0}
            empty={{
              title: "No quarterly filings available",
              detail: "Automatic retrieval did not return usable numbers. Upload a CSV or XLSX on the backend if needed.",
            }}
          >
            {() => <FinancialTable records={records} />}
          </ResourceState>
        </CardContent>
      </Card>

      <section className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Technical indicators</CardTitle>
            <CardDescription>Daily indicator snapshot from complete candles.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState loading={technical.loading} error={technical.error} data={technical.data} onRetry={technical.reload}>
              {(data) =>
                data.status !== "ok" ? (
                  <EmptyState title="Technical analysis unavailable" detail={data.status} />
                ) : (
                  <div className="space-y-3 text-sm">
                    <p>
                      Score <span className="font-semibold">{data.technical_score ?? "—"}</span> · as of{" "}
                      {formatTimestamp(data.as_of)}
                    </p>
                    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                      {Object.entries(data.indicators ?? {}).map(([name, value]) => (
                        <Meta key={name} label={name.replaceAll("_", " ")} value={formatNumber(value, 2)} />
                      ))}
                    </dl>
                  </div>
                )
              }
            </ResourceState>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>News feed</CardTitle>
            <CardDescription>Google News RSS articles with original source links.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState
              loading={news.loading}
              error={news.error}
              data={news.data}
              onRetry={news.reload}
              isEmpty={(data) => (data.important_news ?? data.articles ?? []).length === 0}
              empty={{ title: "No news articles collected", detail: "The news agent returned an empty set." }}
            >
              {(data) => (
                <ul className="space-y-3">
                  {(data.important_news ?? data.articles ?? []).slice(0, 8).map((article) => (
                    <li key={`${article.url}-${article.title}`} className="text-sm">
                      <a href={article.article_url ?? article.url} className="font-medium hover:underline" target="_blank" rel="noreferrer">
                        {article.title}
                      </a>
                      <p className="text-xs text-muted-foreground">
                        {article.publisher ?? "Unknown publisher"} · {formatTimestamp(article.published_at)} ·{" "}
                        {article.sentiment ?? "unscored"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </ResourceState>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Social sentiment</CardTitle>
            <CardDescription>Public discussion is unverified and may be unavailable.</CardDescription>
          </CardHeader>
          <CardContent>
            <ResourceState loading={sentiment.loading} error={sentiment.error} data={sentiment.data} onRetry={sentiment.reload}>
              {(data) => (
                <div className="space-y-3 text-sm">
                  <p className="text-muted-foreground">{data.disclaimer}</p>
                  <dl className="grid grid-cols-3 gap-2">
                    <Meta label="Positive" value={formatPct(data.sentiment_percentages?.positive)} />
                    <Meta label="Negative" value={formatPct(data.sentiment_percentages?.negative)} />
                    <Meta label="Neutral" value={formatPct(data.sentiment_percentages?.neutral)} />
                  </dl>
                  <ul className="space-y-1 text-muted-foreground">
                    {Object.entries(data.source_status ?? {}).map(([source, status]) => (
                      <li key={source}>
                        {source}: {status.status}
                        {status.error ? ` · ${status.error}` : ""}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </ResourceState>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>AI fundamental report</CardTitle>
            <CardDescription>Orchestrator explanation. Missing financials are not invented.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {jobError ? <ErrorState detail={jobError} /> : null}
            {!job && !jobError ? <LoadingState label="Starting research job…" /> : null}
            {job && !TERMINAL.has(job.status) ? <LoadingState label={`Research ${job.status}: ${job.current_step ?? "working"}`} /> : null}
            {report ? (
              <>
                <p>{report.explanations?.financial_changes?.text ?? report.summary ?? "No fundamental explanation is available."}</p>
                <p className="text-muted-foreground">
                  Fundamental score: {String(report.financials?.fundamental_score ?? financials.data?.fundamental_score ?? "—")}
                </p>
              </>
            ) : null}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <ResourceState
          loading={prediction.loading}
          error={prediction.error}
          data={prediction.data}
          onRetry={prediction.reload}
        >
          {(data) => (
            <PredictionCard
              title="Intraday prediction"
              result={mergeHorizon(data.intraday, data.details?.intraday)}
              dataQuality={quote.data?.intraday_quality ?? technical.data?.candle_source?.daily?.status ?? data.status}
              researchCoverage={coverageLabel}
              reasons={reasons}
              risks={risks}
            />
          )}
        </ResourceState>
        <ResourceState
          loading={prediction.loading}
          error={prediction.error}
          data={prediction.data}
          onRetry={prediction.reload}
        >
          {(data) => (
            <PredictionCard
              title="Swing prediction"
              result={mergeHorizon(data.swing, data.details?.swing)}
              dataQuality={technical.data?.candle_source?.daily?.status ?? data.status}
              researchCoverage={coverageLabel}
              reasons={reasons}
              risks={risks}
            />
          )}
        </ResourceState>
      </section>

      <section className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Risks and evidence</CardTitle>
            <CardDescription>Warnings stay visible. Claims keep their source where collected.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {(report?.warnings ?? []).length === 0 && (report?.evidence ?? []).length === 0 && risks.length === 0 ? (
              <EmptyState title="No risks or evidence recorded yet" detail="This panel fills as research agents finish." />
            ) : (
              <>
                <ul className="list-disc space-y-1 pl-5">
                  {[...(report?.warnings ?? []), ...risks].slice(0, 8).map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
                <ul className="space-y-2">
                  {(report?.evidence ?? []).map((item, index) => (
                    <li key={item.id ?? `${item.statement}-${index}`}>
                      <p>{item.statement}</p>
                      <p className="text-muted-foreground">{item.source}</p>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Source links</CardTitle>
            <CardDescription>Original URLs collected from filings, news, and research evidence.</CardDescription>
          </CardHeader>
          <CardContent>
            <SourceLinks
              financials={records}
              news={news.data?.important_news ?? news.data?.articles ?? []}
              evidence={report?.evidence ?? []}
            />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}

function financialRecords(summary: { statement_type_used?: string | null; consolidated?: { records?: FinancialRecord[] }; standalone?: { records?: FinancialRecord[] } } | null) {
  if (!summary) return [];
  if (summary.statement_type_used === "standalone") {
    return summary.standalone?.records ?? [];
  }
  return summary.consolidated?.records ?? summary.standalone?.records ?? [];
}

function FinancialTable({ records }: { records: FinancialRecord[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead className="text-xs uppercase tracking-wide text-muted-foreground">
          <tr>
            <th className="px-2 py-2">Period</th>
            <th className="px-2 py-2">Revenue</th>
            <th className="px-2 py-2">Net profit</th>
            <th className="px-2 py-2">EPS</th>
            <th className="px-2 py-2">Op. margin</th>
          </tr>
        </thead>
        <tbody>
          {records.map((row) => (
            <tr key={`${row.period_end}-${row.fiscal_quarter}`} className="border-t">
              <td className="px-2 py-2">
                FY{row.fiscal_year} Q{row.fiscal_quarter}
                <span className="block text-xs text-muted-foreground">{row.period_end}</span>
              </td>
              <td className="tabular px-2 py-2">{formatCrore(row.revenue)}</td>
              <td className="tabular px-2 py-2">{formatCrore(row.net_profit)}</td>
              <td className="tabular px-2 py-2">{formatNumber(row.eps, 2)}</td>
              <td className="tabular px-2 py-2">{row.operating_margin == null ? "—" : formatPct(Number(row.operating_margin) / 100)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SourceLinks({
  financials,
  news,
  evidence,
}: {
  financials: FinancialRecord[];
  news: Array<{ title?: string; url?: string; article_url?: string }>;
  evidence: Array<{ statement?: string; url?: string | null; source?: string }>;
}) {
  const links = [
    ...financials
      .filter((row) => row.source_url)
      .map((row) => ({ href: row.source_url as string, label: `Filing ${row.period_end}` })),
    ...news
      .filter((row) => row.article_url || row.url)
      .map((row) => ({ href: (row.article_url ?? row.url) as string, label: row.title ?? "News article" })),
    ...evidence.filter((row) => row.url).map((row) => ({ href: row.url as string, label: row.statement ?? row.source ?? "Evidence" })),
  ];
  if (links.length === 0) {
    return <EmptyState title="No source links collected" />;
  }
  return (
    <ul className="space-y-2 text-sm">
      {links.slice(0, 12).map((link) => (
        <li key={link.href}>
          <a href={link.href} className="hover:underline" target="_blank" rel="noreferrer">
            {link.label}
          </a>
        </li>
      ))}
    </ul>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs capitalize text-muted-foreground">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}
