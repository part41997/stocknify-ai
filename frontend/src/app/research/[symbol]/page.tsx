import { Suspense } from "react";

import { StockResearchView } from "@/components/research/stock-research-view";
import { LoadingState } from "@/components/states/loading-state";

async function ResearchDetail({
  params,
  searchParams,
}: {
  params: Promise<{ symbol: string }>;
  searchParams: Promise<{ exchange?: string }>;
}) {
  const { symbol } = await params;
  const query = await searchParams;
  const exchange = query.exchange === "BSE" ? "BSE" : "NSE";
  return <StockResearchView symbol={symbol} exchange={exchange} />;
}

export default function ResearchSymbolPage({
  params,
  searchParams,
}: {
  params: Promise<{ symbol: string }>;
  searchParams: Promise<{ exchange?: string }>;
}) {
  return (
    <Suspense fallback={<LoadingState label="Loading research workspace…" />}>
      <ResearchDetail params={params} searchParams={searchParams} />
    </Suspense>
  );
}
