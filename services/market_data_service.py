import yfinance as yf
import pandas as pd
import warnings
import time


class MarketDataService:

    def __init__(self):
        self.unavailable_tickers = []

    def _batch_download(self, tickers, period, interval, retries=3):
        """Download all tickers in a SINGLE grouped request (parallelised server-side),
        with retries to absorb transient Yahoo throttling/empty responses."""
        tickers = list(tickers)
        data = None
        for attempt in range(retries):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                data = yf.download(
                    tickers,
                    period=period,
                    interval=interval,
                    progress=False,
                    group_by="ticker",
                    threads=True,
                )
            if data is not None and len(data) > 0:
                return data
            if attempt < retries - 1:
                time.sleep(0.6 * (attempt + 1))
        return data

    def _ticker_frame(self, data, ticker):
        """Extract one ticker's OHLCV frame from a grouped (or flat) download,
        dropping rows with no Close. Returns None if the ticker has no usable data."""
        if data is None or len(data) == 0:
            return None
        try:
            if isinstance(data.columns, pd.MultiIndex):
                if ticker not in data.columns.get_level_values(0):
                    return None
                sub = data[ticker]
            else:
                sub = data
        except (KeyError, TypeError):
            return None
        if "Close" in sub.columns:
            sub = sub[sub["Close"].notna()]
        else:
            sub = sub.dropna(how="all")
        return sub if len(sub) > 0 else None

    def compute_table_1(self, universe):
        tickers = [item["Ticker"] for item in universe]
        # One grouped request: a month of daily bars gives last close, previous close,
        # today's (cumulative) volume and the trailing 10-day average volume.
        data = self._batch_download(tickers, period="1mo", interval="1d")

        rows = []
        for item in universe:
            ticker = item["Ticker"]
            sub = self._ticker_frame(data, ticker)
            if sub is None or len(sub) < 2:
                self.unavailable_tickers.append(ticker)
                continue

            close_curr = float(sub["Close"].iloc[-1])
            close_prev = float(sub["Close"].iloc[-2])
            if close_prev == 0:
                self.unavailable_tickers.append(ticker)
                continue

            variation = (close_curr - close_prev) / close_prev
            multiple = close_curr / close_prev

            # Relative volume: today's bar volume vs the previous 10 days' average.
            volume_multiple = 1.0
            if "Volume" in sub.columns:
                vols = sub["Volume"].dropna()
                if len(vols) >= 2:
                    today_volume = float(vols.iloc[-1])
                    avg_volume_10d = float(vols.iloc[:-1].tail(10).mean())
                    if avg_volume_10d > 0:
                        volume_multiple = today_volume / avg_volume_10d

            rows.append({
                "name": item["Name"],
                "variation": variation,
                "multiple": multiple,
                "volume_multiple": volume_multiple
            })

        if not rows:
            return {
                "most_active": pd.DataFrame(),
                "best": pd.DataFrame(),
                "worst": pd.DataFrame()
            }

        df = pd.DataFrame(rows).reset_index(drop=True)

        return {
            "most_active": df.nlargest(5, "volume_multiple"),
            "best": df.nlargest(5, "variation"),
            "worst": df.nsmallest(5, "variation")
        }

    def compute_table_2(self, universe):
        return self._compute_simple_table(universe)

    def compute_table_3(self, universe):
        tickers = [item["Ticker"] for item in universe]
        # Indices need a longer window to guarantee 2 trading days.
        data = self._batch_download(tickers, period="60d", interval="1d")

        results = []
        for item in universe:
            ticker = item["Ticker"]
            sub = self._ticker_frame(data, ticker)
            if sub is None or len(sub) < 1:
                self.unavailable_tickers.append(ticker)
                continue

            close = float(sub["Close"].iloc[-1])
            prev_close = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else close

            if close == prev_close:
                # Only one row (or flat close): fall back to intra-day Open vs Close.
                open_price = float(sub["Open"].iloc[-1]) if "Open" in sub.columns else None
                if open_price and open_price != 0 and open_price != close:
                    variation = (close - open_price) / open_price
                else:
                    variation = None
            elif prev_close != 0:
                variation = (close - prev_close) / prev_close
            else:
                variation = None

            results.append({
                "ticker": ticker,
                "close": close,
                "variation": variation
            })

        return results

    def _compute_simple_table(self, universe):
        tickers = [item["Ticker"] for item in universe]
        data = self._batch_download(tickers, period="1mo", interval="1d")

        results = []
        for item in universe:
            ticker = item["Ticker"]
            sub = self._ticker_frame(data, ticker)
            if sub is None or len(sub) < 1:
                self.unavailable_tickers.append(ticker)
                continue

            close = float(sub["Close"].iloc[-1])
            prev_close = float(sub["Close"].iloc[-2]) if len(sub) >= 2 else close

            if close == prev_close:
                # Only one bar (some indices, e.g. CAC Mid & Small / ^MS190, return a
                # single daily bar): fall back to the intra-day Open vs Close move.
                open_price = float(sub["Open"].iloc[-1]) if "Open" in sub.columns else None
                if open_price and open_price != 0 and open_price != close:
                    variation = (close - open_price) / open_price
                else:
                    variation = None
            elif prev_close != 0:
                variation = (close - prev_close) / prev_close
            else:
                variation = None

            results.append({
                "ticker": ticker,
                "close": close,
                "variation": variation
            })

        return results
