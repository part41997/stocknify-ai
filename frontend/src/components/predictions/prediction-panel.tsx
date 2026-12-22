"use client";

import { useState } from "react";

import { SymbolToolbar } from "@/components/forms/symbol-toolbar";
import { mergeHorizon, PredictionCard } from "@/components/predictions/prediction-card";
import { ResourceState } from "@/components/states/resource-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getCombinedPrediction } from "@/services/predictions";
import type { CombinedPrediction } from "@/types/api";

export function PredictionPanel() {
  const [symbol, setSymbol] = useState("RELIANCE");
  const [exchange, setExchange] = useState<"NSE" | "BSE">("NSE");
  const [result, setResult] = useState<CombinedPrediction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [loaded, setLoaded] = useState(false);

  async function run(nextSymbol: string, nextExchange: "NSE" | "BSE") {
    setSymbol(nextSymbol);
    setExchange(nextExchange);
    setPending(true);
    setError(null);
    try {
      const payload = await getCombinedPrediction(nextSymbol, nextExchange);
      setResult(payload);
      setLoaded(true);
    } catch (caught) {
      setResult(null);
      setLoaded(true);
      setError(caught instanceof Error ? caught.message : "Prediction request failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Run a prediction</CardTitle>
          <CardDescription>
            Independent XGBoost models estimate same-session and 5-session direction. Probabilities come from trained
            models and are not guaranteed.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <SymbolToolbar initialSymbol={symbol} pending={pending} actionLabel="Predict" onSubmit={run} />
          {result ? (
            <p className="mt-3 text-sm text-muted-foreground">
              {[result.symbol, result.exchange ?? exchange, result.status].filter(Boolean).join(" · ")}
              {result.query && result.symbol && result.query.toUpperCase() !== result.symbol.toUpperCase()
                ? ` · resolved from ${result.query}`
                : ""}
              {result.status === "ok" && result.persisted === false
                ? " · not saved because PostgreSQL is unavailable"
                : ""}
            </p>
          ) : null}
        </CardContent>
      </Card>

      {!loaded && !pending ? (
        <p className="text-sm text-muted-foreground">Enter a symbol to load model probabilities.</p>
      ) : (
        <ResourceState loading={pending} error={error} data={result} empty={{ title: "No prediction payload returned" }}>
          {(data) => (
            <div className="grid gap-4 md:grid-cols-2">
              <PredictionCard
                title="Intraday prediction"
                description="Whether session close is meaningfully above, below, or near the open."
                result={mergeHorizon(data.intraday, data.details?.intraday)}
                dataQuality={data.status}
                researchCoverage="Prediction endpoint only"
                reasons={featureReasons(data.details?.intraday?.feature_snapshot)}
                risks={[data.disclaimer]}
              />
              <PredictionCard
                title="Swing prediction"
                description="Whether adjusted close after 5 trading sessions is meaningfully higher, lower, or unchanged."
                result={mergeHorizon(data.swing, data.details?.swing)}
                dataQuality={data.status}
                researchCoverage="Prediction endpoint only"
                reasons={featureReasons(data.details?.swing?.feature_snapshot)}
                risks={[data.disclaimer]}
              />
            </div>
          )}
        </ResourceState>
      )}
    </div>
  );
}

function featureReasons(snapshot?: Record<string, unknown>): string[] {
  if (!snapshot) {
    return [];
  }
  return Object.entries(snapshot)
    .filter(([, value]) => value !== null && value !== undefined && typeof value !== "object")
    .slice(0, 5)
    .map(([key, value]) => `${key.replaceAll("_", " ")}: ${String(value)}`);
}
