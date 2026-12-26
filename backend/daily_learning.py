"""Render Cron entry point: daily news archive and trading-learning discovery."""
from app.learning_memory import ingest_daily_news
from app.learning_discovery import discover_learning_resources

if __name__ == "__main__":
    news = ingest_daily_news()
    learning = discover_learning_resources()
    print({"news": news, "learning_discovery": learning})
