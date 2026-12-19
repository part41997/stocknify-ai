"use client";

import { useState } from "react";

import { SymbolToolbar } from "@/components/forms/symbol-toolbar";
import { EmptyState } from "@/components/states/empty-state";
import { ResourceState } from "@/components/states/resource-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { formatPct, formatTimestamp } from "@/lib/format";
import { getCompanyNews } from "@/services/news";
import { getSocialSentiment } from "@/services/sentiment";

export default function NewsPage() {
  const [symbol, setSymbol] = useState<string | null>(null);
  const [exchange, setExchange] = useState<"NSE" | "BSE">("NSE");
  const news = useAsyncResource(
    () => (symbol ? getCompanyNews(symbol, exchange) : Promise.resolve(null)),
    [symbol, exchange],
  );
  const sentiment = useAsyncResource(
    () => (symbol ? getSocialSentiment(symbol, exchange) : Promise.resolve(null)),
    [symbol, exchange],
  );

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">News & Sentiment</h1>
        <p className="text-sm text-muted-foreground">Company news and unverified public discussion from live agents.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Load a symbol</CardTitle>
          <CardDescription>Articles keep their original links. Denied social sources stay empty.</CardDescription>
        </CardHeader>
        <CardContent>
          <SymbolToolbar
            actionLabel="Load"
            pending={Boolean(symbol) && (news.loading || sentiment.loading)}
            onSubmit={(next, nextExchange) => {
              setSymbol(next);
              setExchange(nextExchange);
            }}
          />
        </CardContent>
      </Card>

      {!symbol ? (
        <EmptyState title="No symbol selected" detail="Enter an NSE or BSE symbol to load news and sentiment." />
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>News feed</CardTitle>
              <CardDescription>{news.data?.summary ?? "Google News RSS collection"}</CardDescription>
            </CardHeader>
            <CardContent>
              <ResourceState
                loading={news.loading}
                error={news.error}
                data={news.data}
                onRetry={news.reload}
                isEmpty={(data) => !data || (data.important_news ?? data.articles ?? []).length === 0}
                empty={{ title: "No news articles collected" }}
              >
                {(data) => (
                  <ul className="space-y-3">
                    {(data?.important_news ?? data?.articles ?? []).slice(0, 12).map((article) => (
                      <li key={`${article.url}-${article.title}`}>
                        <a
                          href={article.article_url ?? article.url}
                          className="font-medium hover:underline"
                          target="_blank"
                          rel="noreferrer"
                        >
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
          <Card>
            <CardHeader>
              <CardTitle>Social sentiment</CardTitle>
              <CardDescription>{sentiment.data?.disclaimer ?? "Public discussion remains unverified."}</CardDescription>
            </CardHeader>
            <CardContent>
              <ResourceState
                loading={sentiment.loading}
                error={sentiment.error}
                data={sentiment.data}
                onRetry={sentiment.reload}
              >
                {(data) => (
                  <div className="space-y-3 text-sm">
                    <dl className="grid grid-cols-3 gap-2">
                      <div>
                        <dt className="text-muted-foreground">Positive</dt>
                        <dd>{formatPct(data?.sentiment_percentages?.positive)}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Negative</dt>
                        <dd>{formatPct(data?.sentiment_percentages?.negative)}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Neutral</dt>
                        <dd>{formatPct(data?.sentiment_percentages?.neutral)}</dd>
                      </div>
                    </dl>
                    <ul className="space-y-1 text-muted-foreground">
                      {Object.entries(data?.source_status ?? {}).map(([source, status]) => (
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
        </div>
      )}
    </div>
  );
}
