"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { searchStocks } from "@/services/stocks";
import type { StockSummary } from "@/types/api";

export function StockSearchForm({
  compact = false,
  destination = "research",
}: {
  compact?: boolean;
  destination?: "research" | "search";
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<StockSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = query.trim();
    if (!next) {
      return;
    }
    if (compact && destination === "research" && /^[A-Za-z0-9.&-]+$/.test(next) && !next.includes(" ")) {
      router.push(`/research/${encodeURIComponent(next.toUpperCase())}?exchange=NSE`);
      return;
    }

    setPending(true);
    setError(null);
    try {
      const items = await searchStocks(next);
      setResults(items);
      setSearched(true);
    } catch (caught) {
      setResults([]);
      setSearched(true);
      setError(caught instanceof Error ? caught.message : "Search failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={onSubmit} className="flex flex-col gap-2 sm:flex-row">
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search NSE/BSE symbol, e.g. RELIANCE"
          aria-label="Stock search"
        />
        <Button type="submit" disabled={pending}>
          {pending ? "Searching…" : compact ? "Open" : "Search"}
        </Button>
      </form>
      {error ? <ErrorState detail={error} /> : null}
      {searched && !error && results.length === 0 ? (
        <EmptyState
          title="No NSE/BSE listings matched"
          detail="Yahoo Finance is unofficial and may be delayed. Try the exact trading symbol."
        />
      ) : null}
      {results.length > 0 ? (
        <ul className="divide-y divide-border rounded-lg border">
          {results.map((item) => (
            <li key={`${item.exchange}-${item.symbol}`}>
              <Link
                href={`/research/${item.symbol}?exchange=${item.exchange}`}
                className="flex flex-col gap-1 px-3 py-3 hover:bg-muted/50 sm:flex-row sm:items-center sm:justify-between"
              >
                <span className="font-medium">
                  {item.symbol} · {item.exchange}
                </span>
                <span className="text-sm text-muted-foreground">{item.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
