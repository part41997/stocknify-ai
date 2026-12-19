import { StockSearchForm } from "@/components/search/stock-search-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function ResearchIndexPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Stock Research</h1>
        <p className="text-sm text-muted-foreground">
          Open a symbol to load profile, candles, financials, technicals, news, sentiment, and model cards.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Choose a stock</CardTitle>
          <CardDescription>Search uses the live backend. No sample prices are inserted here.</CardDescription>
        </CardHeader>
        <CardContent>
          <StockSearchForm />
        </CardContent>
      </Card>
    </div>
  );
}
