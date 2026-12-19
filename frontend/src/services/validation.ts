import { apiRequest } from "@/lib/api/client";

export type ValidationSummary = {
  evaluated: number;
  insufficient_data: number;
  pending: number;
  coverage: number;
  overall_accuracy: number | null;
  class_accuracy: Record<string, number | null>;
  precision: Record<string, number | null>;
  recall: Record<string, number | null>;
  brier: number | null;
  calibration: Array<{ bucket: string; count: number; mean_confidence: number | null; accuracy: number | null }>;
  strategy: {
    net_return: number;
    buy_hold_return: number;
    momentum_return: number;
    trades: number;
  };
  by_stock: Record<string, { count: number; accuracy: number; net_return: number }>;
  by_sector: Record<string, { count: number; accuracy: number; net_return: number }>;
  by_market_condition: Record<string, { count: number; accuracy: number; net_return: number }>;
  equity_curve?: Array<{ evaluated_at?: string; strategy: number; buy_hold: number; momentum: number }>;
};

export type ValidationReport = {
  status: string;
  disclaimer: string;
  retrained: boolean;
  summary: ValidationSummary;
  weekly: Array<ValidationSummary & { period: string }>;
  monthly: Array<ValidationSummary & { period: string }>;
  deterioration: {
    status: string;
    deteriorated: boolean;
    accuracy_drop?: number;
    brier_rise?: number;
    recent_accuracy?: number | null;
    previous_accuracy?: number | null;
  };
};

export function getValidationReport(): Promise<ValidationReport> {
  return apiRequest<ValidationReport>("/predictions/validation");
}

export function runValidation(): Promise<ValidationReport> {
  return apiRequest<ValidationReport>("/predictions/validation/run", { method: "POST" });
}
