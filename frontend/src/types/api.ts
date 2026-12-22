export type HealthComponent = {
  name: string;
  status: string;
  detail?: string | null;
};

export type HealthResponse = {
  status: string;
  app: string;
  environment: string;
  version: string;
  components: HealthComponent[];
};

export type CapabilityStatus = {
  capability: string;
  status: string;
  message: string;
};

export type StockSummary = {
  symbol: string;
  exchange: string;
  name: string;
  sector?: string | null;
};

export type ApiErrorBody = {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
};

export type MarketStatus = {
  status: string;
  exchange: string;
  timezone: string;
  as_of: string;
  session_open: string;
  session_close: string;
  is_open: boolean;
  detail: string;
  is_trading_day?: boolean;
  is_holiday?: boolean;
  holiday_name?: string | null;
  next_trading_day?: string;
};

export type SchedulerJob = {
  id: string;
  name: string;
  cron_expression: string;
  interval_seconds?: number | null;
  next_run_at?: string | null;
  last_run_at?: string | null;
  last_status?: string | null;
  last_reason?: string | null;
};

export type MonitorLog = {
  id: string;
  at: string;
  event: string;
  job_key?: string;
  status?: string;
  reason?: string;
  symbol?: string;
};

export type MonitorAlert = {
  id: string;
  at: string;
  symbol?: string;
  horizon?: string;
  type?: string;
  direction?: string;
  previous_direction?: string;
  reasons?: string[];
};

export type WatchSnapshot = {
  symbol?: string;
  last_price?: number | null;
  latest_timestamp?: string | null;
  data_label?: string;
  live?: boolean;
  is_stale?: boolean;
  technical_score?: number | null;
  candle_count?: number | null;
};

export type SchedulerStatus = {
  enabled: boolean;
  timezone: string;
  job_count: number;
  jobs: SchedulerJob[];
  monitoring_active?: boolean;
  provider_health: Record<string, { status?: string; data_label?: string; live?: boolean; last_error?: string | null; last_success_at?: string | null }>;
  alerts: MonitorAlert[];
  logs: MonitorLog[];
  watch_snapshots: Record<string, WatchSnapshot>;
  daily_reports: Array<Record<string, unknown>>;
  data_label: string;
  live: boolean;
  market_status: MarketStatus;
  websocket_clients?: number;
};

export type Quote = {
  symbol: string;
  exchange: string;
  name?: string | null;
  status: string;
  last_price?: number | null;
  previous_close?: number | null;
  change?: number | null;
  change_pct?: number | null;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  volume?: number | null;
  last_timestamp?: string | null;
  bars?: number;
  sector?: string | null;
  industry?: string | null;
  currency?: string | null;
  provider_symbol?: string | null;
  profile_error?: string;
  intraday_quality?: string;
  intraday_stale?: boolean;
  disclaimer?: string;
};

export type MarketOverview = {
  market_status: MarketStatus;
  nifty50: Quote;
  banknifty: Quote;
  disclaimer: string;
};

export type HistoricalBar = {
  timestamp: string;
  open: string | number;
  high: string | number;
  low: string | number;
  close: string | number;
  volume: string | number;
};

export type PredictionHorizonResult = {
  direction?: "UP" | "DOWN" | "NEUTRAL" | string;
  up_probability?: number;
  down_probability?: number;
  neutral_probability?: number;
  status?: string;
  reason?: string;
  detail?: string;
  horizon?: string;
  model_name?: string;
  model_version?: string;
  as_of?: string;
  feature_snapshot?: Record<string, unknown>;
  disclaimer?: string;
};

export type CombinedPrediction = {
  symbol?: string;
  query?: string;
  exchange?: string;
  status: string;
  reason?: string;
  detail?: string;
  persisted?: boolean;
  disclaimer: string;
  intraday?: PredictionHorizonResult | null;
  swing?: PredictionHorizonResult | null;
  details?: {
    intraday?: PredictionHorizonResult | null;
    swing?: PredictionHorizonResult | null;
  };
};

export type ResearchEvidence = {
  id?: string;
  statement?: string;
  source?: string;
  url?: string | null;
  published_at?: string;
  claim_status?: string;
};

export type ResearchReport = {
  symbol?: string;
  exchange?: string;
  company_name?: string;
  generated_at?: string;
  job_status?: string;
  summary?: string;
  warnings?: string[];
  coverage?: Record<string, string>;
  freshness?: Record<string, Record<string, unknown>>;
  explanations?: Record<string, { text?: string; method?: string }>;
  evidence?: ResearchEvidence[];
  predictions?: CombinedPrediction;
  news?: { important_news?: Array<{ title?: string; url?: string; publisher?: string }> };
  social?: { disclaimer?: string; source_status?: Record<string, { status?: string }> };
  financials?: { fundamental_score?: string | null; statement_type_used?: string | null };
  technical?: { technical_score?: number | null; status?: string };
  llm_status?: string;
  persisted?: boolean;
  disclaimer?: string;
};

export type ResearchJob = {
  id: string;
  query: string;
  symbol?: string | null;
  exchange: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "PARTIAL" | "FAILED";
  current_step?: string | null;
  steps?: Record<string, { status?: string; detail?: string | null }>;
  coverage?: Record<string, string> | null;
  warnings?: string[];
  error_message?: string | null;
  report?: ResearchReport | null;
  persisted?: boolean;
  freshness?: Record<string, Record<string, unknown>>;
};

export type RankedStock = {
  symbol: string;
  exchange: string;
  name?: string;
  last_price?: number | null;
  change_pct?: number | null;
  technical_score?: number | null;
  as_of?: string | null;
};

export type WatchlistItem = {
  symbol: string;
  exchange: string;
  name?: string | null;
  notes?: string | null;
};

export type WatchlistResponse = {
  status: string;
  storage: string;
  items: WatchlistItem[];
};

export type PredictionHistoryItem = {
  id: string;
  symbol?: string | null;
  exchange?: string | null;
  horizon?: string | null;
  direction?: string | null;
  up_probability?: number | null;
  down_probability?: number | null;
  neutral_probability?: number | null;
  predicted_at?: string | null;
  model_version?: string | null;
  status?: string | null;
  source?: string | null;
};

export type PredictionHistoryResponse = {
  status: string;
  database: string;
  items: PredictionHistoryItem[];
};

export type LatestReportItem = {
  job_id?: string;
  symbol?: string;
  exchange?: string;
  status?: string;
  generated_at?: string;
  summary?: string;
  coverage?: Record<string, string>;
};

export type DashboardSnapshot = {
  status: string;
  generated_at: string;
  cached: boolean;
  overview: MarketOverview;
  top_bullish: RankedStock[];
  top_bearish: RankedStock[];
  scan_errors: Array<{ symbol: string; detail: string }>;
  watchlist: WatchlistResponse;
  latest_reports: LatestReportItem[];
  intraday_predictions: PredictionHistoryItem[];
  swing_predictions: PredictionHistoryItem[];
  prediction_history: PredictionHistoryResponse;
  performance: PerformanceSummary;
  disclaimer: string;
};

export type ModelMetrics = {
  accuracy?: number;
  precision?: number;
  recall?: number;
  f1?: number;
  brier?: number;
};

export type ModelSummary = {
  status: string;
  version?: string;
  reason?: string;
  metrics?: Record<string, ModelMetrics>;
  feature_importance?: Record<string, number>;
  backtest?: Record<string, number>;
};

export type PerformanceSummary = {
  status: string;
  tracked_predictions: number;
  disclaimer: string;
  database?: string;
  models?: {
    intraday?: ModelSummary;
    swing?: ModelSummary;
  };
};

export type TechnicalSignal = string | { name?: string; detail?: string; values?: Record<string, unknown> };

export type TechnicalReport = {
  symbol: string;
  exchange: string;
  interval: string;
  status: string;
  as_of?: string | null;
  generated_at?: string;
  technical_score?: number | null;
  indicators?: Record<string, number | null>;
  bullish_signals?: TechnicalSignal[];
  bearish_signals?: TechnicalSignal[];
  neutral_signals?: TechnicalSignal[];
  supporting_evidence?: string[];
  notes?: string[];
  levels?: {
    support?: number | null;
    resistance?: number | null;
    supports?: number[];
    resistances?: number[];
  };
  momentum?: Record<string, number | string | null>;
  candle_source?: Record<string, { status?: string; origin?: string; candles?: number }>;
  persisted?: boolean;
};

export type FinancialRecord = {
  period_end?: string;
  fiscal_year?: number;
  fiscal_quarter?: number;
  statement_type?: string;
  source?: string;
  source_url?: string | null;
  publication_date?: string | null;
  revenue?: string | number | null;
  operating_income?: string | number | null;
  ebitda?: string | number | null;
  net_profit?: string | number | null;
  eps?: string | number | null;
  operating_margin?: string | number | null;
  net_profit_margin?: string | number | null;
  debt?: string | number | null;
  cash_flow?: string | number | null;
  missing_fields?: string[];
};

export type FinancialSummary = {
  symbol: string;
  exchange: string;
  statement_type_used?: string | null;
  fundamental_score?: string | number | null;
  financial_strengths?: string[];
  financial_weaknesses?: string[];
  important_risks?: string[];
  missing_fields?: string[];
  notes?: string[];
  standalone?: { records?: FinancialRecord[]; quarters_compared?: number };
  consolidated?: { records?: FinancialRecord[]; quarters_compared?: number };
  retrieval?: { sources?: unknown; errors?: unknown; upload_required?: boolean };
  upload_required?: boolean;
};

export type NewsArticle = {
  title?: string;
  description?: string;
  publisher?: string;
  url?: string;
  article_url?: string;
  published_at?: string;
  sentiment?: string;
  relevance?: number;
  major_event?: boolean;
  unverified?: boolean;
  claim_status?: string;
};

export type NewsReport = {
  symbol: string;
  company_name?: string;
  generated_at?: string;
  summary?: string;
  llm_status?: string;
  collection_status?: string;
  important_news?: NewsArticle[];
  articles?: NewsArticle[];
  source_status?: Record<string, { status?: string; error?: string }>;
  errors?: string[];
  notes?: string[];
};

export type SentimentReport = {
  symbol: string;
  generated_at?: string;
  disclaimer?: string;
  llm_status?: string;
  source_status?: Record<string, { status?: string; error?: string; posts?: number }>;
  sentiment_percentages?: {
    positive?: number | null;
    negative?: number | null;
    neutral?: number | null;
    sample_size?: number;
  };
  counts?: Record<string, number>;
  notes?: string[];
  posts?: Array<{ title?: string; url?: string; platform?: string; sentiment?: string }>;
};
