from fastapi import FastAPI, status
from typing import List

from .models import DailyWatchStats, VideoWatchedEntry, SummaryStats, CreatorStats
from .services import aggregate_daily, load_raw_entries, aggregate_by_creator, compute_summary

app = FastAPI(title="Instagram Watch Analytics API")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/videos", response_model=List[VideoWatchedEntry])
def get_videos():
    return load_raw_entries()
    
@app.get("/summary", response_model=SummaryStats)
def get_summary():
    entries = load_raw_entries()
    return compute_summary(entries)

@app.get("/creators", response_model=List[CreatorStats])
def get_creators(top_n: int=15):
    entries = load_raw_entries()
    counter = aggregate_by_creator(entries)
    sorted_creators = [
        CreatorStats(author=author, video_count=count)
        for author, count in counter.most_common(top_n)
    ]
    return sorted_creators

@app.get("/timeline/daily", response_model=List[DailyWatchStats])
def get_daily_timeline():
    """
    Return how many videos were watched per calendar day
    """
    entries = load_raw_entries()
    return aggregate_daily(entries)