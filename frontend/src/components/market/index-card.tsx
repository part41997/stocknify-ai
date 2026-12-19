import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { changeTone, formatPct, formatPrice, formatTimestamp, isStaleTimestamp } from "@/lib/format";
import type { Quote } from "@/types/api";

export function IndexCard({ title, quote }: { title: string; quote: Quote }) {
  const tone = changeTone(quote.change_pct ?? quote.change);
  const stale = isStaleTimestamp(quote.last_timestamp);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>
          {quote.status === "ok" ? "Delayed Yahoo daily close" : "Quote unavailable"}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        <p className="tabular text-2xl font-semibold">{formatPrice(quote.last_price)}</p>
        <p className={tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-muted-foreground"}>
          {formatPct(quote.change_pct)} · {formatPrice(quote.change)}
        </p>
        <p className="text-xs text-muted-foreground">{formatTimestamp(quote.last_timestamp)}</p>
        {stale ? <p className="text-xs text-primary">Stale data</p> : null}
      </CardContent>
    </Card>
  );
}
