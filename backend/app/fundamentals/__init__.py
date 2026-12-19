"""Fundamental research agent for NSE/BSE quarterly filings."""

from app.fundamentals.analysis import analyze_financials
from app.fundamentals.connector import FilingConnector

__all__ = ["FilingConnector", "analyze_financials"]
