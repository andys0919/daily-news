import json
import re
from html import unescape
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from issuer_registry import ISSUER_ALIASES


_EVENT_KEY_RE = re.compile(r"[^0-9a-zA-Z_.-]+")
_QUARTER_RE = re.compile(r"\b(?:q([1-4])|([1-4])q|first[- ]quarter|second[- ]quarter|third[- ]quarter|fourth[- ]quarter)\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_TICKER_EXCHANGE_RE = re.compile(
    r"\((?:NASDAQ|NYSE|AMEX|OTC|TWSE|TPE)[:\s]+([A-Z0-9.]{1,10})\)"
)
_DOLLAR_TICKER_RE = re.compile(r"(?<!\w)\$([A-Z]{1,6})(?!\w)")
_TW_TICKER_RE = re.compile(r"\b(\d{4})(?:\.(?:TW|TWO))?\b")

_EARNINGS_KEYWORDS = (
    "earnings",
    "results",
    "revenue",
    "eps",
    "guidance",
    "quarter",
    "quarterly",
    "財報",
    "營收",
    "每股盈餘",
)
_CAPEX_KEYWORDS = ("capex", "capital expenditure", "capital spending", "資本支出")
_POLICY_KEYWORDS = ("tariff", "sanction", "export control", "關稅", "出口管制", "制裁")
# Adverse-guidance phrases that double as "breaking" signals. These are the
# SINGLE source of truth shared with dashboard_export.GUIDANCE_DOWN_PHRASES so the
# two detectors can never silently diverge (that module imports this tuple).
FINANCE_GUIDANCE_ALERT_PHRASES = (
    "profit warning",
    "guidance cut",
    "cuts guidance",
    "cut guidance",
    "lowers guidance",
    "lowered guidance",
    "slashes guidance",
    "財測下修",
)
# Crisis-grade adverse events (distinct from guidance direction) that warrant a
# "breaking" badge. Concept borrowed from worldmonitor's ALERT_KEYWORDS, re-scoped
# to corporate finance and kept specific to limit false positives.
_FINANCE_ALERT_CRISIS_KEYWORDS = (
    "profit alert",
    "credit downgrade",
    "rating downgrade",
    "cuts rating",
    "files for bankruptcy",
    "chapter 11",
    "debt default",
    "bond default",
    "going concern",
    "restatement",
    "accounting fraud",
    "sec probe",
    "sec investigation",
    "sec charges",
    "delisting",
    "trading halt",
    "halts trading",
    "獲利預警",
    "財測調降",
    "評等調降",
    "信評調降",
    "違約",
    "破產",
    "停牌",
    "下市",
    "減資彌補虧損",
)
_FINANCE_ALERT_KEYWORDS = _FINANCE_ALERT_CRISIS_KEYWORDS + FINANCE_GUIDANCE_ALERT_PHRASES
# Negation cues that flip an alert keyword's meaning ("denies any restatement",
# "avoids delisting", "SEC probe found no wrongdoing"). A keyword hit is ignored
# when a negator sits within this many characters of it on either side.
_FINANCE_ALERT_NEGATORS = (
    "deny", "denies", "denied", "avoid", "avoids", "avoided",
    "resolve", "resolves", "resolved", "cleared", "dismiss", "dismissed",
    "rejects", "rejected", "ruled out", "no wrongdoing", "without merit",
    "否認", "避免", "化解", "解除", "駁回", "排除",
)
_FINANCE_ALERT_NEG_WINDOW = 48
_BODY_MIN_CHARS = 120


def _clean_text(text: str | None) -> str:
    return " ".join(unescape(text or "").replace("\xa0", " ").split()).strip()


def _safe_json_loads(value: str) -> Any:
    try:
        return json.loads(value)
    except Exception:
        return None


def _iter_json_ld_objects(soup: BeautifulSoup) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text(" ", strip=True)
        payload = _safe_json_loads(raw)
        if isinstance(payload, list):
            objects.extend(item for item in payload if isinstance(item, dict))
        elif isinstance(payload, dict):
            objects.append(payload)
    return objects


def _first_non_empty(*values: Any) -> str:
    for value in values:
        text = _clean_text(value if isinstance(value, str) else "")
        if text:
            return text
    return ""


def extract_article_page_metadata(html: str, source_url: str) -> dict[str, str]:
    soup = BeautifulSoup(html or "", "html.parser")
    json_ld_objects = _iter_json_ld_objects(soup)

    canonical_tag = soup.find("link", attrs={"rel": lambda value: value and "canonical" in value})
    canonical_url = ""
    if canonical_tag and canonical_tag.get("href"):
        canonical_url = urljoin(source_url, canonical_tag.get("href", ""))

    publisher = ""
    author = ""
    published_raw = ""
    for obj in json_ld_objects:
        publisher = publisher or _clean_text(
            (obj.get("publisher") or {}).get("name")
            if isinstance(obj.get("publisher"), dict)
            else ""
        )
        author_obj = obj.get("author")
        if isinstance(author_obj, dict):
            author = author or _clean_text(author_obj.get("name"))
        elif isinstance(author_obj, list):
            for item in author_obj:
                if isinstance(item, dict):
                    author = author or _clean_text(item.get("name"))
                    if author:
                        break
        published_raw = published_raw or _clean_text(obj.get("datePublished"))

    publisher = publisher or _first_non_empty(
        soup.find("meta", attrs={"property": "og:site_name"}).get("content")
        if soup.find("meta", attrs={"property": "og:site_name"})
        else "",
    )
    author = author or _first_non_empty(
        soup.find("meta", attrs={"name": "author"}).get("content")
        if soup.find("meta", attrs={"name": "author"})
        else "",
    )
    published_raw = published_raw or _first_non_empty(
        soup.find("meta", attrs={"property": "article:published_time"}).get("content")
        if soup.find("meta", attrs={"property": "article:published_time"})
        else "",
        soup.find("meta", attrs={"name": "pubdate"}).get("content")
        if soup.find("meta", attrs={"name": "pubdate"})
        else "",
        soup.find("time").get("datetime") if soup.find("time") else "",
    )

    body_text = ""
    body_source = ""
    article_tag = soup.find("article")
    if article_tag:
        paragraphs = [_clean_text(tag.get_text(" ", strip=True)) for tag in article_tag.find_all("p")]
        paragraphs = [paragraph for paragraph in paragraphs if paragraph]
        if paragraphs:
            body_text = "\n".join(paragraphs)
            body_source = "article"

    if not body_text:
        paragraphs = [_clean_text(tag.get_text(" ", strip=True)) for tag in soup.find_all("p")]
        paragraphs = [paragraph for paragraph in paragraphs if len(paragraph) >= 40]
        if paragraphs:
            body_text = "\n".join(paragraphs[:12])
            body_source = "paragraphs"

    extraction_status = "success" if len(body_text) >= _BODY_MIN_CHARS else "failed"
    return {
        "canonical_url": canonical_url or source_url,
        "publisher": publisher,
        "author": author,
        "published_raw": published_raw,
        "body_text": body_text,
        "body_source": body_source,
        "extraction_status": extraction_status,
    }


def _extract_companies(text: str) -> list[str]:
    matches: list[tuple[int, str]] = []
    upper_text = text.upper()
    for alias in ISSUER_ALIASES:
        position = upper_text.find(alias.alias.upper())
        if position < 0:
            continue
        matches.append((position, alias.company_name))
    matches.sort(key=lambda item: item[0])
    companies: list[str] = []
    for _position, company_name in matches:
        if company_name not in companies:
            companies.append(company_name)
    return companies


def _extract_tickers(text: str) -> list[str]:
    tickers: list[str] = []
    for pattern in (_TICKER_EXCHANGE_RE, _DOLLAR_TICKER_RE):
        for match in pattern.findall(text):
            ticker = str(match).upper()
            if ticker not in tickers:
                tickers.append(ticker)
    for match in _TW_TICKER_RE.findall(text):
        if match not in tickers:
            tickers.append(match)
    upper_text = text.upper()
    registry_matches: list[tuple[int, str]] = []
    for alias in ISSUER_ALIASES:
        position = upper_text.find(alias.alias.upper())
        if position < 0:
            continue
        registry_matches.append((position, alias.ticker))
    registry_matches.sort(key=lambda item: item[0])
    for _position, ticker in registry_matches:
        if ticker not in tickers:
            tickers.append(ticker)
    return tickers


def _classify_event_type(text: str) -> str:
    text_lc = text.lower()
    if any(keyword in text_lc for keyword in _EARNINGS_KEYWORDS):
        return "earnings"
    if any(keyword in text_lc for keyword in _CAPEX_KEYWORDS):
        return "capex"
    if any(keyword in text_lc for keyword in _POLICY_KEYWORDS):
        return "policy"
    if "10-q" in text_lc or "10-k" in text_lc or "8-k" in text_lc:
        return "filing"
    return "news"


def classify_finance_alert(text: str) -> bool:
    """Return True when *text* signals an adverse, market-moving event.

    Lightweight, display-only breaking-news detector. Computed on demand (e.g.
    at dashboard export) so it needs no DB column or re-enrichment pass. A
    keyword hit is ignored when a negation cue sits next to it, so exculpatory
    headlines ("denies any restatement", "avoids delisting") are not flagged.
    """
    text_lc = (text or "").lower()
    for keyword in _FINANCE_ALERT_KEYWORDS:
        start = text_lc.find(keyword)
        while start != -1:
            window = text_lc[
                max(0, start - _FINANCE_ALERT_NEG_WINDOW):
                start + len(keyword) + _FINANCE_ALERT_NEG_WINDOW
            ]
            if not any(neg in window for neg in _FINANCE_ALERT_NEGATORS):
                return True
            start = text_lc.find(keyword, start + 1)
    return False


def _extract_period(text: str, published) -> str:
    quarter_match = _QUARTER_RE.search(text)
    year_match = _YEAR_RE.search(text)
    year_value = year_match.group(1) if year_match else str(getattr(published, "year", ""))
    if not quarter_match:
        return year_value or getattr(published, "date", lambda: None)().isoformat()

    normalized_quarter = ""
    raw_match = quarter_match.group(0).lower()
    if quarter_match.group(1):
        normalized_quarter = f"q{quarter_match.group(1)}"
    elif quarter_match.group(2):
        normalized_quarter = f"q{quarter_match.group(2)}"
    elif "first" in raw_match:
        normalized_quarter = "q1"
    elif "second" in raw_match:
        normalized_quarter = "q2"
    elif "third" in raw_match:
        normalized_quarter = "q3"
    elif "fourth" in raw_match:
        normalized_quarter = "q4"
    return f"{year_value}{normalized_quarter}" if year_value else normalized_quarter


def build_article_event_metadata(article: Any) -> dict[str, Any]:
    title = _clean_text(getattr(article, "title", ""))
    body = _clean_text(getattr(article, "body_text", "") or getattr(article, "summary", ""))
    combined = f"{title}\n{body}"
    event_type = _classify_event_type(combined)
    companies = _extract_companies(combined)
    tickers = _extract_tickers(combined)
    primary_token = (tickers[0] if tickers else (companies[0].lower() if companies else "headline")).lower()
    market = "tw" if tickers and tickers[0].isdigit() else "us"
    period = _extract_period(combined, getattr(article, "published", None))
    raw_key = f"{market}:{primary_token}:{event_type}:{period}"
    event_key = _EVENT_KEY_RE.sub("-", raw_key).strip("-")
    return {
        "companies": companies,
        "tickers": tickers,
        "event_type": event_type,
        "event_key": event_key,
    }


def apply_article_event_metadata(article: Any) -> Any:
    metadata = build_article_event_metadata(article)
    article.companies = metadata["companies"]
    article.tickers = metadata["tickers"]
    article.event_type = metadata["event_type"]
    article.event_key = metadata["event_key"]
    return article


def should_enrich_article(article: Any, min_priority: int = 8) -> bool:
    source_priority = int(getattr(article, "source_priority", 0) or 0)
    if source_priority >= min_priority:
        return True
    text = _clean_text(getattr(article, "title", "")) + " " + _clean_text(
        getattr(article, "summary", "")
    )
    return _classify_event_type(text) in {"earnings", "capex", "policy", "filing"}
