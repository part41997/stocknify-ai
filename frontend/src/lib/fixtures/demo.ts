/**
 * DEMO FIXTURES — UI development only.
 * These values are invented sample rows for layout work.
 * Production components must not import this module unless
 * NEXT_PUBLIC_USE_DEMO_FIXTURES=true.
 */

import type {
  DashboardSnapshot,
  NewsReport,
  Quote,
  SentimentReport,
  TechnicalReport,
} from "@/types/api";

export const DEMO_BANNER =
  "DEMO FIXTURES — UI development only. These figures are not live market data.";

export const DEMO_QUOTE: Quote = {
  symbol: "DEMO",
  exchange: "NSE",
  name: "Demo Fixture Ltd",
  status: "ok",
  last_price: 100,
  previous_close: 99,
  change: 1,
  change_pct: 0.0101,
  last_timestamp: "2026-01-01T10:00:00+05:30",
  disclaimer: DEMO_BANNER,
};

export const DEMO_DASHBOARD: DashboardSnapshot = {
  status: "ok",
  generated_at: "2026-01-01T10:00:00+05:30",
  cached: false,
  overview: {
    market_status: {
      status: "closed",
      exchange: "NSE",
      timezone: "Asia/Kolkata",
      as_of: "2026-01-01T10:00:00+05:30",
      session_open: "09:15",
      session_close: "15:30",
      is_open: false,
      detail: "DEMO FIXTURE — market status placeholder.",
    },
    nifty50: { ...DEMO_QUOTE, symbol: "NIFTY50", name: "NIFTY 50" },
    banknifty: { ...DEMO_QUOTE, symbol: "NIFTYBANK", name: "BANKNIFTY" },
    disclaimer: DEMO_BANNER,
  },
  top_bullish: [{ symbol: "DEMO", exchange: "NSE", name: "Demo Fixture Ltd", last_price: 100, technical_score: 80 }],
  top_bearish: [{ symbol: "SAMPLE", exchange: "NSE", name: "Sample Fixture Ltd", last_price: 50, technical_score: 20 }],
  scan_errors: [],
  watchlist: { status: "ok", storage: "demo_fixture", items: [{ symbol: "DEMO", exchange: "NSE", name: "Demo Fixture Ltd" }] },
  latest_reports: [],
  intraday_predictions: [],
  swing_predictions: [],
  prediction_history: { status: "empty", database: "demo_fixture", items: [] },
  performance: { status: "ok", tracked_predictions: 0, disclaimer: DEMO_BANNER },
  disclaimer: DEMO_BANNER,
};

export const DEMO_TECHNICAL: TechnicalReport = {
  symbol: "DEMO",
  exchange: "NSE",
  interval: "1d",
  status: "ok",
  technical_score: 50,
  supporting_evidence: ["DEMO FIXTURE — not a live technical report."],
};

export const DEMO_NEWS: NewsReport = {
  symbol: "DEMO",
  summary: "DEMO FIXTURE — no live articles.",
  important_news: [],
};

export const DEMO_SENTIMENT: SentimentReport = {
  symbol: "DEMO",
  disclaimer: DEMO_BANNER,
  sentiment_percentages: { positive: null, negative: null, neutral: null, sample_size: 0 },
};
