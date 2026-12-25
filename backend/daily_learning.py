"""Render Cron entry point: daily public-news archive."""
from app.learning_memory import ingest_daily_news

if __name__ == "__main__":
    print(ingest_daily_news())
