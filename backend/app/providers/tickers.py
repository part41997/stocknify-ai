"""NSE/BSE and Yahoo ticker resolution."""

YAHOO_EXCHANGE_MAP = {
    "NSI": "NSE",
    "NSE": "NSE",
    "BSE": "BSE",
}

INDEX_UNIVERSE: dict[str, dict[str, str]] = {
    "NIFTY50": {"yahoo": "^NSEI", "name": "NIFTY 50", "exchange": "NSE"},
    "NIFTYBANK": {"yahoo": "^NSEBANK", "name": "NIFTY Bank", "exchange": "NSE"},
    "BANKNIFTY": {"yahoo": "^NSEBANK", "name": "NIFTY Bank", "exchange": "NSE"},
    "NIFTYIT": {"yahoo": "^CNXIT", "name": "NIFTY IT", "exchange": "NSE"},
    "NIFTYAUTO": {"yahoo": "^CNXAUTO", "name": "NIFTY Auto", "exchange": "NSE"},
    "NIFTYPHARMA": {"yahoo": "^CNXPHARMA", "name": "NIFTY Pharma", "exchange": "NSE"},
    "NIFTYFMCG": {"yahoo": "^CNXFMCG", "name": "NIFTY FMCG", "exchange": "NSE"},
    "NIFTYMETAL": {"yahoo": "^CNXMETAL", "name": "NIFTY Metal", "exchange": "NSE"},
    "NIFTYENERGY": {"yahoo": "^CNXENERGY", "name": "NIFTY Energy", "exchange": "NSE"},
    "NIFTYREALTY": {"yahoo": "^CNXREALTY", "name": "NIFTY Realty", "exchange": "NSE"},
    "NIFTYINFRA": {"yahoo": "^CNXINFRA", "name": "NIFTY Infra", "exchange": "NSE"},
}


def resolve_yahoo_ticker(symbol: str, exchange: str = "NSE") -> str:
    """Map an NSE/BSE symbol or index code to a Yahoo Finance ticker."""

    raw = symbol.strip().upper()
    if raw in INDEX_UNIVERSE:
        return INDEX_UNIVERSE[raw]["yahoo"]
    if raw.startswith("^") or raw.endswith(".NS") or raw.endswith(".BO"):
        return raw
    if exchange.upper() == "BSE":
        return f"{raw}.BO"
    return f"{raw}.NS"


def split_yahoo_ticker(provider_symbol: str) -> tuple[str, str]:
    """Return (symbol, exchange) from a Yahoo ticker."""

    ticker = provider_symbol.strip().upper()
    for code, meta in INDEX_UNIVERSE.items():
        if ticker == meta["yahoo"]:
            return code, meta["exchange"]
    if ticker.endswith(".NS"):
        return ticker[:-3], "NSE"
    if ticker.endswith(".BO"):
        return ticker[:-3], "BSE"
    return ticker, "NSE"


def exchange_from_yahoo(exchange_code: str | None, provider_symbol: str) -> str | None:
    if provider_symbol.upper().endswith(".NS") or provider_symbol.startswith("^"):
        return "NSE"
    if provider_symbol.upper().endswith(".BO"):
        return "BSE"
    if exchange_code:
        return YAHOO_EXCHANGE_MAP.get(exchange_code.upper())
    return None
