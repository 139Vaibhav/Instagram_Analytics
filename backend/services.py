import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
from typing import List, Dict, Tuple

from .models import VideoWatchedEntry, CreatorStats, SummaryStats, DailyWatchStats

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "videos_watched.json"

# Load raw entries from the JSON file
def load_raw_entries() -> List[VideoWatchedEntry]:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    
    items = raw.get("impressions_history_videos_watched", [])
    entries: List[VideoWatchedEntry] = []

    for item in items:
        smd = item.get("string_map_data", {})
        author = smd.get("Author", {}).get("value")
        timestamp = smd.get("Time", {}).get("timestamp")

        if author is not None and  timestamp is not None:
            entries.append(VideoWatchedEntry(author=author, timestamp=timestamp))

    return entries

# Aggregate entries by creator
def aggregate_by_creator(entries: List[VideoWatchedEntry]) -> Counter:
    """
    Returns a Counter mapping author -> video count
    """
    counter = Counter()
    for e in entries:
        counter[e.author] += 1
    return counter

# Compute summary statistics
def compute_summary(entries: List[VideoWatchedEntry], top_n: int=10) -> SummaryStats:
    by_creator_counter = aggregate_by_creator(entries)

    # Prepare CreatorStats for top N creators
    top_creators_list: List[CreatorStats] = [
        CreatorStats(author=author, video_count=count)
        for author, count in by_creator_counter.most_common(top_n)
    ]

    # Convert counter to plain dict for JSON
    by_creator_dict: Dict[str, int] = dict(by_creator_counter)

    return SummaryStats(
        total_videos=len(entries),
        total_creators=len(by_creator_counter),
        top_creators=top_creators_list,
        by_creator=by_creator_dict,
    )

# Compute daily watch statistics
def aggregate_daily(entries: List[VideoWatchedEntry]) -> List[DailyWatchStats]:
    """
    Group watched videos by calendar date (UTC + 9:00) JST and count how many per day
    """
    counter: Counter = Counter()
    for e in entries:
        dt = datetime.fromtimestamp(e.timestamp, tz=timezone.utc).astimezone(timezone(timedelta(hours=9)))
        day = dt.date()
        counter[day] += 1

    #sort the date ascending
    daily_stats = [
        DailyWatchStats(date=day, video_count=count)
        for day, count in sorted(counter.items(), key=lambda x: x[0])
    ]
    return daily_stats