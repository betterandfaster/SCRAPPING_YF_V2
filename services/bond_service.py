import re
import time
import urllib.request


class BoursoramaBondService:
    """Scrapes 10Y sovereign bond yields (spot + daily variation) from Boursorama.

    Yahoo/yfinance has no European sovereign yields, so we read the spot rate and
    the previous close straight from each instrument's Boursorama quote page and
    compute the daily move in basis points (BP) = (spot - previous_close) * 100.
    """

    BASE_URL = "https://www.boursorama.com/bourse/taux/cours/{code}/"

    # Placeholder suffix -> Boursorama instrument code (10Y benchmark)
    INSTRUMENTS = {
        "US": "2xUSABM10A",
        "FR": "2xFRABM10A",
        "DE": "2xDEUBM10A",
        "IT": "2xITABM10A",
    }

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
        )
    }

    def __init__(self):
        self.unavailable = []

    @staticmethod
    def _to_float(text):
        """Parse a Boursorama-formatted number ('3 645,12' / '3 645,12') to float."""
        cleaned = (
            text.replace(" ", "")
            .replace(" ", "")
            .replace(" ", "")
            .replace(",", ".")
        )
        return float(cleaned)

    def _fetch_html(self, code, retries=3):
        url = self.BASE_URL.format(code=code)
        req = urllib.request.Request(url, headers=self.HEADERS)
        last_err = None
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return resp.read().decode("utf-8", "ignore")
            except Exception as e:  # noqa: BLE001 - network/HTTP errors are all transient here
                last_err = e
                if attempt < retries - 1:
                    time.sleep(0.6 * (attempt + 1))
        raise last_err

    def _parse(self, html):
        """Extract spot and previous close from the main faceplate quote block."""
        i = html.find("c-faceplate__price")
        if i == -1:
            return None
        block = html[i:i + 800]

        m_last = re.search(r"data-ist-last[^>]*>([^<]+)<", block)
        if not m_last:
            return None
        try:
            spot = self._to_float(m_last.group(1))
        except ValueError:
            return None

        prev_close = None
        m_prev = re.search(r"data-ist-previousclose[^>]*>([^<]+)<", html)
        if m_prev:
            try:
                prev_close = self._to_float(m_prev.group(1))
            except ValueError:
                prev_close = None

        # Boursorama already publishes the daily move in BP next to the spot
        # (e.g. "+2,7 BP"); use it directly, and fall back to computing it from
        # the previous close if that field is ever missing or malformed.
        variation_bp = None
        m_var = re.search(r"data-ist-variation[^>]*>([^<]+)<", block)
        if m_var:
            raw = m_var.group(1).upper().replace("BP", "")
            try:
                variation_bp = self._to_float(raw)
            except ValueError:
                variation_bp = None
        if variation_bp is None and prev_close is not None:
            variation_bp = (spot - prev_close) * 100
        if variation_bp is None:
            return None

        return {
            "spot": spot,
            "prev_close": prev_close,
            "variation_bp": variation_bp,
        }

    def fetch(self, key):
        code = self.INSTRUMENTS[key]
        try:
            data = self._parse(self._fetch_html(code))
        except Exception:  # noqa: BLE001
            data = None
        if data is None:
            self.unavailable.append(key)
        return data

    def fetch_all(self):
        return {key: self.fetch(key) for key in self.INSTRUMENTS}
