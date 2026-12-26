"""Discover legal trading-learning resource metadata daily; never scrape copyrighted book text."""
from __future__ import annotations
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

QUERIES = ["trading risk management", "market microstructure technical analysis",
           "behavioral finance trading psychology", "algorithmic trading backtesting",
           "Indian securities market derivatives"]

def discover_learning_resources(limit_per_query: int = 8):
    from .learning_memory import save_record
    discovered, errors, seen = 0, [], set()
    for query in QUERIES:
        url = "https://openlibrary.org/search.json?" + urlencode({
            "q": query, "limit": min(max(limit_per_query, 1), 10),
            "fields": "key,title,author_name,first_publish_year,edition_count,subject"})
        try:
            req = Request(url, headers={"User-Agent": "BharatTradeLearningBot/1.0 (educational metadata discovery)"})
            with urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
            for doc in data.get("docs", []):
                key, title = doc.get("key"), (doc.get("title") or "").strip()
                if not key or not title or key in seen:
                    continue
                seen.add(key)
                resource = {
                    "source": "Open Library", "source_url": "https://openlibrary.org" + key,
                    "catalog_id": key, "title": title[:240],
                    "authors": (doc.get("author_name") or [])[:5],
                    "first_publish_year": doc.get("first_publish_year"),
                    "edition_count": doc.get("edition_count"),
                    "subjects": (doc.get("subject") or [])[:12],
                    "discovered_at": datetime.now(timezone.utc).isoformat(),
                    "content_status": "metadata_only",
                    "verification_note": "Catalog metadata only. Availability, licensing and book contents are not verified; do not infer book teachings from title or subjects."
                }
                save_record("learning_resource", resource)
                discovered += 1
        except Exception as exc:
            errors.append({"query": query, "error": type(exc).__name__})
    run = {"run_at": datetime.now(timezone.utc).isoformat(),
           "resources_discovered": discovered, "queries": len(QUERIES),
           "source_errors": errors,
           "scope": "Open Library catalog metadata only; no copyrighted book text downloaded."}
    save_record("learning_discovery_run", run)
    return run
