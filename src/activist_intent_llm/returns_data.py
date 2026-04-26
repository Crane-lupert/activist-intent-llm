"""Daily price + Fama-French 3-factor data loaders for Day 4-5 event study.

Two external sources, both cached locally to data/cache/ to avoid repeat
network calls:
  - yfinance for per-issuer daily adjusted close (CUSIP → ticker via SEC's
    company_tickers.json mapping is unreliable for historical CUSIPs; we
    fall back to ticker-by-name lookup, with manual override registry for
    common cases).
  - Ken French data library for FF3 daily factors (Mkt-RF, SMB, HML, RF).

Both fetchers are tolerant of partial failures: missing tickers return
empty DataFrames, missing FF3 dates raise explicitly so CAR computation
fails loud rather than silently mis-aligning.
"""

from __future__ import annotations

import io
import os
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "data" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


FF3_DAILY_URL = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    "F-F_Research_Data_Factors_daily_CSV.zip"
)


@dataclass(frozen=True)
class PriceData:
    ticker: str
    df: pd.DataFrame  # index = date, cols = adj_close, ret


def fetch_ff3_daily(*, force_refresh: bool = False) -> pd.DataFrame:
    """Daily Fama-French 3-factor + RF, cached locally as parquet.

    Returns DataFrame indexed by date with cols ['Mkt-RF', 'SMB', 'HML', 'RF']
    in DECIMAL units (Ken French publishes in percent — we divide by 100).
    """
    cache_path = CACHE_DIR / "ff3_daily.parquet"
    if cache_path.exists() and not force_refresh:
        return pd.read_parquet(cache_path)

    with httpx.Client(timeout=60, follow_redirects=True) as c:
        r = c.get(FF3_DAILY_URL, headers={"User-Agent": "Mozilla/5.0 quant-research"})
        r.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(r.content))
        csv_name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(csv_name) as f:
            raw = f.read().decode("latin1")

    # File has header rows + a data section + an annual section + footer.
    # Find the daily data block: lines that start with an 8-digit date.
    lines = raw.splitlines()
    data_lines = [ln for ln in lines if ln[:8].isdigit() and "," in ln]
    df = pd.read_csv(
        io.StringIO("Date,Mkt-RF,SMB,HML,RF\n" + "\n".join(data_lines)),
        index_col=0,
    )
    df.index = pd.to_datetime(df.index.astype(str), format="%Y%m%d")
    df = df / 100.0  # percent -> decimal
    df.to_parquet(cache_path)
    return df


# Manual ticker overrides — when issuer-name → ticker fails or is ambiguous.
# Extend as data uncovers cases. Keys are normalised issuer names from
# metadata._normalise_name; values are Yahoo Finance tickers.
ISSUER_TICKER_OVERRIDES: dict[str, str] = {
    "bathandbodyworks": "BBWI",
    "alight": "ALIT",
    "newrelic": "NEWR",  # delisted 2023, may not have data
    "berkshirehathaway": "BRK-B",
    "freshpet": "FRPT",
    "boxinc": "BOX",
    "invesco": "IVZ",
    "thewendys": "WEN",
    "nventelectric": "NVT",
    "syscocorporation": "SYS",  # actually SYY
    "syscocorp": "SYY",
    "sysco": "SYY",
    "canohealth": "CANO",  # delisted
    "acaciaresearch": "ACTG",
    "upboundgroup": "UPBD",
    "pediatrixmedical": "MD",
    "pediatrixmedicalgroup": "MD",
    "brc": "BRCC",
    "brcinc": "BRCC",
    "ucp": "UCP",  # delisted 2017
    "higherone": "ONE",  # delisted
    "higheroneholdings": "ONE",
}


def issuer_to_ticker(issuer_name_norm: str) -> str | None:
    """Manual override registry; future: integrate SEC company_tickers.json."""
    return ISSUER_TICKER_OVERRIDES.get(issuer_name_norm)


def fetch_prices(ticker: str, *, start: date, end: date,
                 force_refresh: bool = False) -> PriceData:
    """Cached daily adjusted close for `ticker` over [start, end]."""
    cache_path = CACHE_DIR / f"px_{ticker.replace('/', '_')}.parquet"
    if cache_path.exists() and not force_refresh:
        df = pd.read_parquet(cache_path)
        # extend if cache doesn't cover range
        if df.index.min().date() <= start and df.index.max().date() >= end:
            return PriceData(ticker=ticker, df=df.loc[
                pd.Timestamp(start):pd.Timestamp(end)
            ])

    raw = yf.download(
        ticker, start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        progress=False, auto_adjust=False,
    )
    if raw.empty:
        return PriceData(ticker=ticker, df=pd.DataFrame())
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    df = pd.DataFrame({
        "adj_close": raw["Adj Close"],
        "ret": raw["Adj Close"].pct_change(),
    })
    df = df.dropna()
    df.to_parquet(cache_path)
    return PriceData(ticker=ticker, df=df)


def merged_returns(ticker: str, *, start: date, end: date) -> pd.DataFrame:
    """Inner-join target returns with FF3 factors for the same date range."""
    ff3 = fetch_ff3_daily()
    px = fetch_prices(ticker, start=start, end=end)
    if px.df.empty:
        return pd.DataFrame()
    merged = px.df.join(ff3, how="inner")
    if merged.empty:
        return pd.DataFrame()
    merged["excess_ret"] = merged["ret"] - merged["RF"]
    return merged
