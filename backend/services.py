import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter, deque
from typing import List, Dict, Tuple

from .gemini_client import client

from .models import VideoWatchedEntry, CreatorStats, SummaryStats, DailyWatchStats, ClassifiedCreator, CreatorClassification
from .gemini_rate_limiter import _rate_limited_generate_content

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "videos_watched.json"
CLASSIFICATION_PATH = Path(__file__).resolve().parent / "data" / "creator_classifications.json"

CONTENT_CATEGORIES = [
    "Tech/Programming",
    "Self-improvement",
    "Comedy/Memes",
    "Fitness",
    "Travel",
    "Food",
    "Business/Finance",
    "News/Politics",
    "Lifestyle/Vlog",
    "Other",
]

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

def load_classification() -> Dict[str, CreatorClassification]:
    """
    Load cached data classification from JSON file
    Returns a dict: author -> CreatorClassification
    """
    if not CLASSIFICATION_PATH.exists():
        return {}

    with CLASSIFICATION_PATH.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    result: Dict[str, CreatorClassification] = {}
    for author, data in raw.items():
        result[author] = CreatorClassification(**data)
    return result

def save_classifications(classifications: Dict[str, CreatorClassification]) -> None:
    """
    Save creator classification to JSON file.
    Stored as: {author: {author, category, reason}, ...}
    """
    CLASSIFICATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    serializable = {author: cc.model_dump() for author, cc in classifications.items()}

    with CLASSIFICATION_PATH.open("w", encoding='utf-8') as f:
        json.dump(serializable, f, ensure_ascii=False, indent=2)

def gemini_classify_author(author: str) -> CreatorClassification:
    """
    Gemini classification logic
    """
    prompt = f"""
    You are classifying Instagram reel creators into content types.

    Given the creator handle, choose exactly ONE category from this list:
    {CONTENT_CATEGORIES}

    Respond ONLY with a single JSON object on one line, no extra text:
    {{"category": "<one of the categories>", "reason": "<short explanation>"}}

    Creator handle: {author}
    """
    response = _rate_limited_generate_content(prompt)

    text = (response.text or "").strip()

    try:
        data = json.loads(text)
        category = data.get("category", "Other")
        reason = data.get("reason")
    except Exception:
        category = "Other"
        reason = "Failed to parse model response as JSON"

    if category not in CONTENT_CATEGORIES:
        category = "Other"

    return CreatorClassification(
        author=author,
        category=category,
        reason=reason
    )

def rebuild_classification(entries: List[VideoWatchedEntry]) -> Dict[str, CreatorClassification]:
    """
    Rebuild the classification cache for all authors
    """
    authors = {e.author for e in entries}

    classifications: Dict[str, CreatorClassification] = {}
    for author in authors:
        classifications[author] = gemini_classify_author(author)
    
    save_classifications(classifications)
    return classifications

def get_classified_creators(entries: List[VideoWatchedEntry]) -> List[ClassifiedCreator]:
    """
    Comibne creator stats (video_count) with cached classifications
    If some authors are missing in cache, classify them and update the cache
    """
    by_creator_counter = aggregate_by_creator(entries)
    cached = load_classification()

    updated=False

    # Ensure all authors have a classification
    for author in by_creator_counter.keys():
        if author not in cached:
            cached[author] = gemini_classify_author(author)
            updated = True
    
    if updated:
        save_classifications(cached)

    # Build list of ClassifiedCreator
    result: List[ClassifiedCreator] = []
    for author, video_count in by_creator_counter.most_common():
        cc = cached.get(
            author,
            CreatorClassification(author=author, category="Uncategorized", reason=None), 
        )
        result.append(
            ClassifiedCreator(
                author=author,
                video_count=video_count,
                category=cc.category,
                reason=cc.reason
            )
        )
    
    return result