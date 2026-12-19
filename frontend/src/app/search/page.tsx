import { StockSearchForm } from "@/components/search/stock-search-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function SearchPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Stock Search</h1>
        <p className="text-sm text-muted-foreground">Look up NSE and BSE listings through the backend provider layer.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Find a listing</CardTitle>
          <CardDescription>Yahoo Finance data is unofficial and not guaranteed real-time.</CardDescription>
        </CardHeader>
        <CardContent>
          <StockSearchForm />
        </CardContent>
      </Card>
    </div>
  );
}
