import { PredictionPanel } from "@/components/predictions/prediction-panel";

export default function PredictionsPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">AI Predictions</h1>
        <p className="text-sm text-muted-foreground">Locked model probabilities for intraday and swing horizons.</p>
      </div>
      <PredictionPanel />
    </div>
  );
}
