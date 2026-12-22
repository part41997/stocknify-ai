"use client";

import { FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function SymbolToolbar({
  initialSymbol = "",
  pending = false,
  actionLabel = "Load",
  onSubmit,
}: {
  initialSymbol?: string;
  pending?: boolean;
  actionLabel?: string;
  onSubmit: (symbol: string, exchange: "NSE" | "BSE") => void;
}) {
  const [symbol, setSymbol] = useState(initialSymbol);
  const [exchange, setExchange] = useState<"NSE" | "BSE">("NSE");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = symbol.trim().toUpperCase();
    if (!next) {
      return;
    }
    onSubmit(next, exchange);
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
      <Input
        value={symbol}
        onChange={(event) => setSymbol(event.target.value)}
        placeholder="Symbol or company name, e.g. RELIANCE or Vikram Solar"
        aria-label="Symbol"
      />
      <select
        value={exchange}
        onChange={(event) => setExchange(event.target.value === "BSE" ? "BSE" : "NSE")}
        className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
        aria-label="Exchange"
      >
        <option value="NSE">NSE</option>
        <option value="BSE">BSE</option>
      </select>
      <Button type="submit" disabled={pending}>
        {pending ? "Loading…" : actionLabel}
      </Button>
    </form>
  );
}
