import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatProbability, formatTimestamp } from "@/lib/format";
import type { PredictionHorizonResult } from "@/types/api";

function directionTone(direction?: string) {
  if (direction === "UP") return "text-up";
  if (direction === "DOWN") return "text-down";
  return "text-muted-foreground";
}

export function PredictionCard({
  title,
  description,
  result,
  dataQuality,
  researchCoverage,
  reasons = [],
  risks = [],
}: {
  title: string;
  description?: string;
  result?: PredictionHorizonResult | null;
  dataQuality?: string | null;
  researchCoverage?: string | null;
  reasons?: string[];
  risks?: string[];
}) {
  const hasProbabilities =
    result?.direction !== undefined &&
    result.up_probability !== undefined &&
    result.down_probability !== undefined &&
    result.neutral_probability !== undefined;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>
          {description ?? "Probabilities come only from the trained model and are not guaranteed."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {hasProbabilities ? (
          <>
            <div className="flex items-end justify-between gap-3">
              <div>
                <p className="text-xs uppercase tracking-wide text-muted-foreground">Direction</p>
                <p className={`text-2xl font-semibold ${directionTone(result.direction)}`}>{result.direction}</p>
              </div>
              <Badge variant="outline">{result.status ?? "ok"}</Badge>
            </div>
            <dl className="grid grid-cols-3 gap-2">
              <div className="rounded-md bg-muted/60 p-2">
                <dt className="text-xs text-muted-foreground">UP</dt>
                <dd className="tabular font-medium text-up">{formatProbability(result.up_probability)}</dd>
              </div>
              <div className="rounded-md bg-muted/60 p-2">
                <dt className="text-xs text-muted-foreground">DOWN</dt>
                <dd className="tabular font-medium text-down">{formatProbability(result.down_probability)}</dd>
              </div>
              <div className="rounded-md bg-muted/60 p-2">
                <dt className="text-xs text-muted-foreground">NEUTRAL</dt>
                <dd className="tabular font-medium">{formatProbability(result.neutral_probability)}</dd>
              </div>
            </dl>
            <dl className="grid gap-2 sm:grid-cols-2">
              <Meta label="Model version" value={result.model_version ?? "unavailable"} />
              <Meta label="Prediction timestamp" value={formatTimestamp(result.as_of)} />
              <Meta label="Data quality" value={dataQuality ?? "unavailable"} />
              <Meta label="Research coverage" value={researchCoverage ?? "not collected"} />
            </dl>
            <ReasonList title="Major reasons" items={reasons} empty="No model-side reasons were returned." />
            <ReasonList title="Risks" items={risks} empty="No additional risks were returned." />
          </>
        ) : (
          <p className="text-muted-foreground">{rejectionMessage(result)}</p>
        )}
      </CardContent>
    </Card>
  );
}

function rejectionMessage(result?: PredictionHorizonResult | null): string {
  if (!result) {
    return "No trained-model probabilities are available for this request.";
  }
  if (result.detail) {
    return result.detail;
  }
  if (result.reason === "unresolved_symbol") {
    return "This company name could not be matched to an NSE/BSE symbol. Search the stock and use the exchange ticker.";
  }
  if (result.reason === "incomplete_data") {
    return "Price history is incomplete, so the model did not produce probabilities.";
  }
  if (result.reason) {
    return `${result.status ?? "unavailable"}: ${result.reason}`;
  }
  return "No trained-model probabilities are available for this request.";
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}

function ReasonList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return (
    <div>
      <p className="mb-1 text-xs uppercase tracking-wide text-muted-foreground">{title}</p>
      {items.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5">
          {items.slice(0, 5).map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">{empty}</p>
      )}
    </div>
  );
}

export function mergeHorizon(
  publicResult?: PredictionHorizonResult | null,
  detail?: PredictionHorizonResult | null,
): PredictionHorizonResult | null {
  if (!publicResult && !detail) {
    return null;
  }
  return { ...(publicResult ?? {}), ...(detail ?? {}) };
}
