from __future__ import annotations

import argparse
import json
import logging
import asyncio
from datetime import datetime
from typing import List, Dict, Any
from pydantic import BaseModel, Field, ValidationError
from dateutil import tz

# Modern Twitter scraping via twscrape
try:
    from twscrape import API
    TWSCRAPE_AVAILABLE = True
    print("twscrape imported successfully")
except ImportError:
    TWSCRAPE_AVAILABLE = False
    print("twscrape not available - install with: uv pip install twscrape")

IST = tz.gettz("Asia/Kolkata")

# Pydantic models (guardrails)
class Tweet(BaseModel):
    id: int
    username: str
    user_id: str | None = None
    url: str
    date: str = Field(..., description="ISO8601 with timezone, e.g., 2025-08-25T22:13:00+05:30")
    content: str
    lang: str | None = None
    like_count: int | None = None
    retweet_count: int | None = None
    reply_count: int | None = None
    quote_count: int | None = None

class UserTweets(BaseModel):
    username: str
    tweet_count: int
    tweets: List[Tweet]

class ScrapeResult(BaseModel):
    tool: str = "twscrape"
    collected_at: str
    users: List[UserTweets]

# Scraper backend
async def scrape_user_with_twscrape_async(username: str, limit: int) -> List[Dict[str, Any]]:
    """Modern twscrape backend"""
    if not TWSCRAPE_AVAILABLE:
        raise RuntimeError("twscrape is not available.")
    
    api = API()
    items = []
    
    try:
        # Collect tweets
        tweet_count = 0
        async for tweet in api.user_tweets(username, limit=limit):
            if tweet_count >= limit:
                break
                
            # Convert to IST timezone
            dt = tweet.date.astimezone(IST).isoformat()
            
            # Build tweet data
            tweet_data = {
                "id": tweet.id,
                "username": tweet.user.username if tweet.user else username,
                "user_id": str(tweet.user.id) if tweet.user else None,
                "url": f"https://twitter.com/{username}/status/{tweet.id}",
                "date": dt,
                "content": tweet.rawContent or tweet.content or "",
                "lang": getattr(tweet, "lang", None),
                "like_count": getattr(tweet, "likeCount", None) or 0,
                "retweet_count": getattr(tweet, "retweetCount", None) or 0,
                "reply_count": getattr(tweet, "replyCount", None) or 0,
                "quote_count": getattr(tweet, "quoteCount", None) or 0,
            }
            
            items.append(tweet_data)
            tweet_count += 1
            
        logging.info(f"Collected {len(items)} tweets from @{username}")
        
    except Exception as e:
        logging.error(f"Error scraping @{username} with twscrape: {e}")
        logging.info("Note: twscrape may require account setup for some users. See documentation.")
        
    return items

def scrape_user_with_twscrape(username: str, limit: int) -> List[Dict[str, Any]]:
    """Synchronous wrapper for async twscrape function"""
    return asyncio.run(scrape_user_with_twscrape_async(username, limit))

# Pluggable "scrape_tool" shim
def scrape_user(username: str, limit: int, backend: str = "twscrape") -> List[Dict[str, Any]]:
    """
    Use twscrape as the primary backend
    """
    if backend == "twscrape":
        return scrape_user_with_twscrape(username, limit)
    else:
        raise NotImplementedError(f"Backend {backend} not supported. Use 'twscrape'.")

# Orchestration
def collect(usernames: List[str], limit_per_user: int, backend: str = "twscrape") -> ScrapeResult:
    users_block: List[UserTweets] = []
    
    for u in usernames:
        logging.info(f"Scraping @{u} (limit={limit_per_user}, backend={backend})")
        raw = scrape_user(u, limit_per_user, backend=backend)
        
        # Validate each tweet with guardrails
        validated = []
        for t in raw:
            try:
                validated.append(Tweet(**t))
            except ValidationError as ve:
                logging.warning(f"Validation failed for a tweet from @{u}: {ve}")
                
        users_block.append(UserTweets(username=u, tweet_count=len(validated), tweets=validated))

    result = ScrapeResult(
        tool=backend,
        collected_at=datetime.now(IST).isoformat(),
        users=users_block
    )
    return result

def save_json(obj: BaseModel, out_path: str) -> None:
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(json.loads(obj.model_dump_json()), f, ensure_ascii=False, indent=2)

# CLI
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Agent 1: X Data Collector (twscrape)")
    p.add_argument("--usernames", type=str, required=True,
                   help="Comma-separated X usernames (without @)")
    p.add_argument("--limit", type=int, default=50,
                   help="Max tweets per user")
    p.add_argument("--backend", type=str, default="twscrape",
                   help="Scraper backend: twscrape")
    p.add_argument("--out", type=str, default="data/tweets_raw.json",
                   help="Output JSON path")
    p.add_argument("--min-per-user", type=int, default=10,
                   help="Warn if collected tweets per user is below this")
    return p.parse_args()

def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    args = parse_args()
    usernames = [u.strip().lstrip("@") for u in args.usernames.split(",") if u.strip()]
    
    if not TWSCRAPE_AVAILABLE:
        logging.error("twscrape not available. Install with: uv pip install twscrape")
        return
    
    try:
        result = collect(usernames, args.limit, args.backend)
        
        # Simple guardrail: warn on thin data
        for u in result.users:
            if u.tweet_count < args.min_per_user:
                logging.warning(f"@{u.username} has only {u.tweet_count} tweets collected.")

        save_json(result, args.out)
        logging.info(f"Saved JSON → {args.out}")
        
    except Exception as e:
        logging.error(f"Error during scraping: {e}")
        logging.info("If you get auth errors, you may need to configure accounts with twscrape.")

if __name__ == "__main__":
    main()