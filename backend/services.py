import json
from pathlib import Path
from collections import Counter
from typing import List, Dict, Tuple

from .models import VideoWatchedEntry, CreatorStats, SummaryStats

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "videos_watched.json"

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

def aggregate_by_creator(entries: List[VideoWatchedEntry]) -> Counter:
    """
    Returns a Counter mapping author -> video count
    """
    counter = Counter()
    for e in entries:
        counter[e.author] += 1
    return counter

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