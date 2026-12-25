"""Source-linked market research using public RSS feeds (no paid API key)."""
from __future__ import annotations
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote
from urllib.request import Request, urlopen
import re
import feedparser

FEEDS = [
    ("Google News · India markets", "https://news.google.com/rss/search?q=India+stock+market+NIFTY+SENSEX+when:2d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google News · RBI and Indian economy", "https://news.google.com/rss/search?q=RBI+India+inflation+GDP+monetary+policy+when:7d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google News · FII and DII flows", "https://news.google.com/rss/search?q=India+FII+DII+flows+institutional+investors+when:7d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google News · Indian companies and results", "https://news.google.com/rss/search?q=India+NSE+BSE+earnings+results+corporate+announcements+when:2d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google News · SEBI and regulation", "https://news.google.com/rss/search?q=SEBI+India+market+regulation+when:7d&hl=en-IN&gl=IN&ceid=IN:en"),
    ("Google News · Global markets and macro", "https://news.google.com/rss/search?q=US+markets+Federal+Reserve+China+oil+geopolitics+when:2d&hl=en-IN&gl=IN&ceid=IN:en"),
]
POSITIVE = {"growth","profit","surge","gain","record","strong","beats","upgrade","inflow","easing","recovery","rally","rises","positive"}
NEGATIVE = {"fall","drop","loss","crash","weak","misses","downgrade","outflow","inflation","war","crisis","selloff","decline","cuts","negative"}
RISK_TERMS = {"rbi","reserve bank","fed","federal reserve","inflation","cpi","wpi","gdp","budget","election","crude","oil","rupee","fii","dii","sebi","nse","bse"}

def _published(entry):
    for key in ("published", "updated"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).isoformat()
            except (TypeError, ValueError, OverflowError):
                pass
    return None

def _sentiment(text):
    words = set(re.findall(r"[a-z]+", text.lower()))
    pos, neg = len(words & POSITIVE), len(words & NEGATIVE)
    label = "positive_tone" if pos > neg else "negative_tone" if neg > pos else "mixed_or_unclear"
    return {"label": label, "positive_terms": pos, "negative_terms": neg,
            "note": "Headline keyword heuristic only; not a validated market-sentiment model."}

def _event_classification(text):
    low = text.lower()
    groups = {
        "central_bank_policy": ("rbi", "reserve bank", "federal reserve", "fed rate", "monetary policy"),
        "inflation_and_growth": ("inflation", "cpi", "wpi", "gdp", "economic growth"),
        "government_and_budget": ("union budget", "budget", "government policy", "election"),
        "regulatory": ("sebi", "regulation", "nse circular", "bse circular"),
        "institutional_flows": ("fii", "fpi", "dii", "foreign institutional"),
        "corporate_results": ("quarterly results", "earnings", "profit", "revenue", "results"),
        "global_macro_and_commodities": ("crude oil", "brent", "china", "geopolitical", "us treasury"),
    }
    matched = [name for name, terms in groups.items() if any(term in low for term in terms)]
    return {"event_categories": matched or ["general_market_news"],
            "potential_market_relevance": "review_required" if matched else "unclassified",
            "classification_note": "Keyword-based discovery label only; not a verified event-impact assessment."}

def _fetch(url):
    req = Request(url, headers={"User-Agent": "BharatIntradayAI/0.1 public RSS reader"})
    with urlopen(req, timeout=8) as response:
        return feedparser.parse(response.read())

def get_briefing(query: str | None = None, limit: int = 25):
    feeds = FEEDS
    if query and query.strip():
        q = quote(query.strip())
        feeds = [("Google News search", f"https://news.google.com/rss/search?q={q}+when:7d&hl=en-IN&gl=IN&ceid=IN:en")]
    items, errors = [], []
    for source_name, url in feeds:
        try:
            parsed = _fetch(url)
            for entry in parsed.entries[:15]:
                title = re.sub(r"\s+", " ", entry.get("title", "")).strip()
                link = entry.get("link")
                if not title or not link: continue
                summary = re.sub(r"<[^>]+>", " ", entry.get("summary", ""))
                text = (title + " " + summary).strip()
                low = text.lower()
                items.append({
                    "title": title, "url": link, "publisher_feed": source_name,
                    "published_at": _published(entry),
                    "summary": re.sub(r"\s+", " ", summary).strip()[:500],
                    "sentiment": _sentiment(text),
                    "topics": [term for term in RISK_TERMS if term in low][:8],
                    **_event_classification(text),
                })
        except Exception as exc:
            errors.append({"source": source_name, "error": type(exc).__name__})
    seen, unique = set(), []
    for item in sorted(items, key=lambda x: x["published_at"] or "", reverse=True):
        if item["url"] not in seen:
            seen.add(item["url"]); unique.append(item)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "query": query,
        "source_type": "Public RSS discovery (Google News RSS)",
        "items": unique[:max(1, min(limit, 50))],
        "source_errors": errors,
        "methodology": "Headlines are discovery leads. Open original publisher links and verify facts, dates and context. Keyword tone is not predictive sentiment.",
        "data_status": "PUBLIC_RSS_RESEARCH",
    }
