"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { ResourceState } from "@/components/states/resource-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAsyncResource } from "@/hooks/use-async-resource";
import { addWatchlistItem, getWatchlist, removeWatchlistItem } from "@/services/watchlist";

export default function WatchlistPage() {
  const watchlist = useAsyncResource(() => getWatchlist(), []);
  const [symbol, setSymbol] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  async function onAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = symbol.trim().toUpperCase();
    if (!next) return;
    try {
      await addWatchlistItem(next, "NSE");
      setSymbol("");
      setMessage(`Added ${next}.`);
      watchlist.reload();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "Unable to add symbol");
    }
  }

  async function onRemove(itemSymbol: string, exchange: string) {
    try {
      await removeWatchlistItem(itemSymbol, exchange);
      watchlist.reload();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "Unable to remove symbol");
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Watchlist</h1>
        <p className="text-sm text-muted-foreground">Personal symbols stored by the backend. The list starts empty.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Add a symbol</CardTitle>
          <CardDescription>Uses PostgreSQL when available, otherwise the local watchlist file.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onAdd} className="flex flex-col gap-2 sm:flex-row">
            <Input value={symbol} onChange={(event) => setSymbol(event.target.value)} placeholder="NSE symbol" aria-label="Watchlist symbol" />
            <Button type="submit">Add</Button>
          </form>
          {message ? <p className="mt-2 text-sm text-muted-foreground">{message}</p> : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Saved symbols</CardTitle>
        </CardHeader>
        <CardContent>
          <ResourceState
            loading={watchlist.loading}
            error={watchlist.error}
            data={watchlist.data}
            onRetry={watchlist.reload}
            isEmpty={(data) => data.items.length === 0}
            empty={{ title: "Watchlist is empty", detail: "Add an NSE symbol to start tracking it here." }}
          >
            {(data) => (
              <ul className="divide-y divide-border">
                {data.items.map((item) => (
                  <li key={`${item.exchange}-${item.symbol}`} className="flex items-center justify-between gap-3 py-3">
                    <Link href={`/research/${item.symbol}?exchange=${item.exchange}`} className="hover:underline">
                      {item.symbol} · {item.exchange} · {item.name ?? item.symbol}
                    </Link>
                    <Button variant="outline" size="sm" onClick={() => void onRemove(item.symbol, item.exchange)}>
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </ResourceState>
        </CardContent>
      </Card>
    </div>
  );
}
